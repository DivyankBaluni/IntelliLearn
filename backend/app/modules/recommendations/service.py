"""Recommendations service: deterministic mastery/prereq ranking (REC-1..3)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import EventType, MaterialStatus, RecStatus, RecType
from app.core.errors import ConflictError, NotFoundError
from app.core.events import record_event
from app.modules.analytics.models import TopicMastery
from app.modules.courses.models import Course
from app.modules.materials.models import Material
from app.modules.recommendations.models import Recommendation
from app.modules.recommendations.schemas import (
    RecommendationListOut,
    RecommendationOut,
    RecommendationRefreshOut,
    RecommendationStatusUpdate,
)
from app.modules.topics.models import Topic, TopicPrerequisite
from app.modules.users.models import User


def _require_owned_course(db: Session, current_user: User, course_id: uuid.UUID) -> Course:
    course = db.execute(
        select(Course).where(Course.id == course_id, Course.owner_id == current_user.id)
    ).scalar_one_or_none()
    if course is None:
        raise NotFoundError("Course not found.", code="course_not_found")
    return course


def _to_out(
    rec: Recommendation,
    topic_titles: dict[uuid.UUID, str],
    material_titles: dict[uuid.UUID, str],
) -> RecommendationOut:
    comps = {
        str(k): float(v)
        for k, v in (rec.score_components or {}).items()
        if isinstance(v, int | float)
    }
    return RecommendationOut(
        id=rec.id,
        topic_id=rec.topic_id,
        topic_title=topic_titles.get(rec.topic_id, "Topic"),
        material_id=rec.material_id,
        material_title=material_titles.get(rec.material_id) if rec.material_id else None,
        rec_type=RecType(rec.rec_type),
        rank=rec.rank,
        priority_score=float(rec.priority_score),
        reason_codes=list(rec.reason_codes or []),
        explanation=rec.explanation,
        status=RecStatus(rec.status),
        generated_at=rec.generated_at,
        score_components=comps,
    )


def list_recommendations(
    db: Session,
    current_user: User,
    course_id: uuid.UUID,
    *,
    status_filter: RecStatus = RecStatus.ACTIVE,
) -> RecommendationListOut:
    """List latest recommendations for a course ordered by rank (REC-1)."""
    _require_owned_course(db, current_user, course_id)
    rows = (
        db.execute(
            select(Recommendation)
            .where(
                Recommendation.user_id == current_user.id,
                Recommendation.course_id == course_id,
                Recommendation.status == status_filter.value,
            )
            .order_by(Recommendation.generated_at.desc(), Recommendation.rank.asc())
        )
        .scalars()
        .all()
    )
    if rows:
        latest_batch = rows[0].batch_id
        rows = [r for r in rows if r.batch_id == latest_batch]
        rows.sort(key=lambda r: r.rank)

    topic_titles = {
        row[0]: str(row[1])
        for row in db.execute(
            select(Topic.id, Topic.title).where(Topic.course_id == course_id)
        ).all()
    }
    mat_ids = [r.material_id for r in rows if r.material_id is not None]
    material_titles: dict[uuid.UUID, str] = {}
    if mat_ids:
        material_titles = {
            row[0]: str(row[1])
            for row in db.execute(
                select(Material.id, Material.title).where(Material.id.in_(mat_ids))
            ).all()
        }

    return RecommendationListOut(items=[_to_out(r, topic_titles, material_titles) for r in rows])


def refresh_recommendations(
    db: Session,
    current_user: User,
    course_id: uuid.UUID,
    settings: Settings,
) -> RecommendationRefreshOut:
    """Recompute deterministic recommendations from mastery and prerequisites (REC-2)."""
    _require_owned_course(db, current_user, course_id)
    now = datetime.now(UTC)

    db.execute(
        update(Recommendation)
        .where(
            Recommendation.user_id == current_user.id,
            Recommendation.course_id == course_id,
            Recommendation.status == RecStatus.ACTIVE.value,
        )
        .values(status=RecStatus.SUPERSEDED.value, acted_at=now)
    )

    topics = list(
        db.execute(
            select(Topic)
            .where(Topic.course_id == course_id)
            .order_by(Topic.position.asc(), Topic.created_at.asc())
        )
        .scalars()
        .all()
    )
    if not topics:
        db.commit()
        return RecommendationRefreshOut(batch_id=uuid.uuid4(), items=[])

    mastery_by_topic = {
        tm.topic_id: tm
        for tm in db.execute(
            select(TopicMastery).where(
                TopicMastery.user_id == current_user.id,
                TopicMastery.course_id == course_id,
            )
        )
        .scalars()
        .all()
    }

    ready_mats_by_topic: dict[uuid.UUID, list[Material]] = defaultdict(list)
    for mat in (
        db.execute(
            select(Material)
            .where(
                Material.course_id == course_id,
                Material.status == MaterialStatus.READY.value,
            )
            .order_by(Material.created_at.asc())
        )
        .scalars()
        .all()
    ):
        ready_mats_by_topic[mat.topic_id].append(mat)

    prereqs_by_topic: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    topic_ids = [t.id for t in topics]
    for tid, pid in db.execute(
        select(TopicPrerequisite.topic_id, TopicPrerequisite.prerequisite_topic_id).where(
            TopicPrerequisite.topic_id.in_(topic_ids)
        )
    ).all():
        prereqs_by_topic[tid].append(pid)

    prior_default = settings.mastery_prior_alpha / (
        settings.mastery_prior_alpha + settings.mastery_prior_beta
    )

    scored: list[
        tuple[float, int, Topic, Material | None, RecType, list[str], str, dict[str, float]]
    ] = []
    for idx, topic in enumerate(topics):
        tm = mastery_by_topic.get(topic.id)
        attempts = tm.attempts_count if tm is not None else 0
        mastery = float(tm.mastery_score) if tm is not None else prior_default
        weakness = max(0.0, 1.0 - mastery)
        unassessed_bonus = 0.25 if attempts == 0 else 0.0

        prereq_weak = any(
            (
                mastery_by_topic.get(pid) is None
                or float(mastery_by_topic[pid].mastery_score) < settings.mastery_weak_threshold
            )
            for pid in prereqs_by_topic.get(topic.id, [])
        )
        prereq_gap = 0.20 if prereq_weak else 0.0

        if tm is not None and tm.last_attempt_at is not None:
            last_dt = (
                tm.last_attempt_at.replace(tzinfo=UTC)
                if tm.last_attempt_at.tzinfo is None
                else tm.last_attempt_at.astimezone(UTC)
            )
            days_since = max(0.0, (now - last_dt).total_seconds() / 86400.0)
            staleness = min(0.20, (days_since / 30.0) * 0.20)
        else:
            staleness = 0.05

        priority = min(
            1.0,
            round(0.55 * weakness + unassessed_bonus + prereq_gap + staleness, 4),
        )
        ready_mats = ready_mats_by_topic.get(topic.id, [])
        first_mat = ready_mats[0] if ready_mats else None

        pct = round(mastery * 100)
        if attempts == 0:
            if first_mat is not None:
                rec_type = RecType.ASSESS_TOPIC
                reasons = ["unassessed_topic"]
                explanation = (
                    f"{topic.title} has not been assessed yet. "
                    "Take a short quiz to establish your baseline mastery."
                )
            else:
                rec_type = RecType.STUDY_MATERIAL
                reasons = ["unassessed_topic", "no_ready_material"]
                explanation = (
                    f"{topic.title} has no ready study materials yet. "
                    "Upload a PDF into this topic to start practising."
                )
        elif mastery < settings.mastery_weak_threshold:
            if prereq_weak:
                rec_type = RecType.REVIEW_TOPIC
                reasons = ["weak_mastery", "prerequisite_gap"]
                explanation = (
                    f"Mastery on {topic.title} is {pct}% ({attempts} attempts) and a "
                    "prerequisite topic needs reinforcement. Review the material first."
                )
            else:
                rec_type = RecType.PRACTICE_QUIZ
                reasons = ["weak_mastery"]
                explanation = (
                    f"Mastery on {topic.title} is {pct}% ({attempts} attempts), below the "
                    f"{round(settings.mastery_weak_threshold * 100)}% target. "
                    "Practise a focused quiz."
                )
        elif mastery < settings.mastery_strong_threshold:
            rec_type = RecType.PRACTICE_QUIZ
            reasons = ["developing_mastery"]
            explanation = (
                f"Mastery on {topic.title} is {pct}% ({attempts} attempts). "
                "One more quiz can push this topic into strong mastery."
            )
        else:
            rec_type = RecType.REVIEW_TOPIC
            reasons = ["maintain_strong_mastery"]
            explanation = (
                f"Mastery on {topic.title} is strong at {pct}% ({attempts} attempts). "
                "Schedule a light review later to retain it."
            )

        components = {
            "weakness": round(weakness, 4),
            "unassessed_bonus": round(unassessed_bonus, 4),
            "prereq_gap": round(prereq_gap, 4),
            "staleness": round(staleness, 4),
        }
        scored.append((priority, idx, topic, first_mat, rec_type, reasons, explanation, components))

    scored.sort(key=lambda item: (-item[0], item[1]))
    batch_id = uuid.uuid4()
    created: list[Recommendation] = []
    topic_titles = {t.id: t.title for t in topics}
    material_titles: dict[uuid.UUID, str] = {}

    for rank, (priority, _, topic, rec_mat, rec_type, reasons, explanation, comps) in enumerate(
        scored, start=1
    ):
        if rec_mat is not None:
            material_titles[rec_mat.id] = rec_mat.title
        rec = Recommendation(
            user_id=current_user.id,
            course_id=course_id,
            topic_id=topic.id,
            material_id=rec_mat.id if rec_mat else None,
            rec_type=rec_type.value,
            rank=rank,
            priority_score=Decimal(f"{priority:.4f}"),
            score_components=dict(comps),
            reason_codes=reasons,
            explanation=explanation,
            status=RecStatus.ACTIVE.value,
            batch_id=batch_id,
            generated_at=now,
        )
        db.add(rec)
        created.append(rec)

    db.flush()
    record_event(
        db,
        user_id=current_user.id,
        course_id=course_id,
        event_type=EventType.RECOMMENDATION_REFRESHED,
        entity_type="recommendation_batch",
        entity_id=batch_id,
        payload={"count": len(created)},
    )
    db.commit()
    for rec in created:
        db.refresh(rec)

    return RecommendationRefreshOut(
        batch_id=batch_id,
        items=[_to_out(r, topic_titles, material_titles) for r in created],
    )


def update_recommendation_status(
    db: Session,
    current_user: User,
    recommendation_id: uuid.UUID,
    payload: RecommendationStatusUpdate,
) -> RecommendationOut:
    """Dismiss or complete an active recommendation (REC-3)."""
    rec = db.execute(
        select(Recommendation).where(
            Recommendation.id == recommendation_id,
            Recommendation.user_id == current_user.id,
        )
    ).scalar_one_or_none()
    if rec is None:
        raise NotFoundError("Recommendation not found.", code="recommendation_not_found")
    if rec.status != RecStatus.ACTIVE.value:
        raise ConflictError(
            "Only active recommendations can be updated.",
            code="recommendation_not_active",
        )

    rec.status = payload.status
    rec.acted_at = datetime.now(UTC)
    record_event(
        db,
        user_id=current_user.id,
        course_id=rec.course_id,
        topic_id=rec.topic_id,
        event_type=EventType.RECOMMENDATION_STATUS_CHANGED,
        entity_type="recommendation",
        entity_id=rec.id,
        payload={"status": payload.status},
    )
    db.commit()
    db.refresh(rec)

    topic = db.get(Topic, rec.topic_id)
    mat = db.get(Material, rec.material_id) if rec.material_id else None
    return _to_out(
        rec,
        {rec.topic_id: topic.title} if topic else {},
        {rec.material_id: mat.title} if rec.material_id and mat else {},
    )
