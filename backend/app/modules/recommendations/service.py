"""Adaptive topic-level recommendation engine (Stage 3, REC-1..3)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import (
    AttemptStatus,
    EventType,
    MaterialStatus,
    PlanStatus,
    RecStatus,
    RecType,
    TaskStatus,
)
from app.core.errors import ConflictError, NotFoundError
from app.core.events import record_event
from app.modules.analytics.models import LearningEvent, TopicMastery
from app.modules.courses.models import Course
from app.modules.materials.models import DocumentChunk, Material
from app.modules.planner.models import GlobalStudySession, StudyPlan, StudyTask
from app.modules.quizzes.models import AttemptAnswer, Question, Quiz, QuizAttempt
from app.modules.recommendations.models import Recommendation
from app.modules.recommendations.schemas import (
    RecommendationListOut,
    RecommendationOut,
    RecommendationRefreshOut,
    RecommendationStatusUpdate,
)
from app.modules.topics.models import Topic, TopicPrerequisite
from app.modules.users.models import User

_MAX_CURATED_RECOMMENDATIONS = 7
_COMPLEXITY_ORDER = {"low": 0, "medium": 1, "high": 2}


def _require_owned_course(db: Session, current_user: User, course_id: uuid.UUID) -> Course:
    course = db.execute(
        select(Course).where(Course.id == course_id, Course.owner_id == current_user.id)
    ).scalar_one_or_none()
    if course is None:
        raise NotFoundError("Course not found.", code="course_not_found")
    return course


def _priority_label(score: float, reasons: list[str]) -> str:
    if "maintain_strong_mastery" in reasons:
        return "Optional review"
    if score >= 0.65 or "exam_urgent" in reasons or "weak_mastery" in reasons:
        return "High priority"
    return "Recommended next"


def _derive_category_and_action(
    *,
    rec_type: str,
    reasons: list[str],
    complexity: str,
    has_ready_material: bool,
) -> tuple[str, str]:
    if "exam_urgent" in reasons:
        return "Exam preparation", (
            "Practice focused exam quiz" if has_ready_material else "Review key exam concepts"
        )
    if "prerequisite_gap" in reasons:
        return "Strengthen fundamentals", "Review prerequisite concepts first"
    if "weak_mastery" in reasons or "stale_mastery" in reasons:
        return "Revise", "Review notes and retake a practice quiz"
    if "developing_mastery" in reasons:
        return "Practice", "Take a focused quiz to strengthen mastery"
    if "challenge_topic" in reasons or (complexity == "high" and "unlocked_next" in reasons):
        return "Challenge yourself", "Explore in Study Partner or take a challenging quiz"
    if "unlocked_next" in reasons:
        return "Learn next", (
            "Study in Study Partner or take a baseline quiz"
            if has_ready_material
            else "Upload notes for this topic"
        )
    if "start_here" in reasons:
        return "Start here", (
            "Read notes & ask Study Partner" if has_ready_material else "Upload notes to begin"
        )
    if "maintain_strong_mastery" in reasons:
        return "Optional review", "Light spaced revision when needed"
    if rec_type == RecType.PRACTICE_QUIZ.value:
        return "Practice", "Take a practice quiz"
    return "Learn next", "Study this topic"


def _build_evidence_items(
    *,
    topic: Topic | None,
    comps: dict[str, float],
    reasons: list[str],
) -> list[str]:
    items: list[str] = []
    attempts = int(comps.get("attempts_count", 0))
    if attempts == 0:
        items.append("No quiz attempts yet — good fit for a baseline check")
    else:
        acc_pct = round(comps.get("accuracy", 0.0) * 100)
        items.append(f"{acc_pct}% quiz accuracy across {attempts} attempt(s)")
    mistakes = int(comps.get("recent_mistakes", 0))
    if mistakes > 0:
        items.append(f"{mistakes} recent incorrect answer(s) to revisit")
    sp_q = int(comps.get("study_partner_questions", 0))
    if sp_q > 0:
        items.append(f"Explored with {sp_q} Study Partner question(s)")
    mat_views = int(comps.get("material_views", 0))
    if mat_views > 0:
        items.append(f"Viewed material {mat_views} time(s)")
    completed_tasks = int(comps.get("completed_tasks", 0))
    if completed_tasks > 0:
        items.append(f"{completed_tasks} completed study session(s)")
    days_since_study = comps.get("days_since_study")
    if isinstance(days_since_study, int | float) and days_since_study >= 1.0:
        items.append(f"Last studied {int(round(days_since_study))} day(s) ago")
    ready_mats = int(comps.get("ready_materials", 0))
    if ready_mats > 0:
        items.append(f"{ready_mats} ready material(s)")
    if topic is not None and topic.importance_score >= 0.7:
        items.append("Strong topic emphasis in uploaded notes")
    if "exam_urgent" in reasons:
        items.append("Upcoming exam date within 14 days")
    return items


def _to_out(
    rec: Recommendation,
    topics_by_id: dict[uuid.UUID, Topic],
    material_titles: dict[uuid.UUID, str],
    prereqs_by_topic: dict[uuid.UUID, list[uuid.UUID]],
    unlocks_by_topic: dict[uuid.UUID, list[uuid.UUID]],
) -> RecommendationOut:
    comps = {
        str(k): float(v)
        for k, v in (rec.score_components or {}).items()
        if isinstance(v, int | float)
    }
    topic = topics_by_id.get(rec.topic_id)
    reasons = list(rec.reason_codes or [])
    complexity = topic.complexity if topic else "medium"
    est_minutes = int(topic.estimated_minutes) if topic else 45
    cat_label, next_action = _derive_category_and_action(
        rec_type=rec.rec_type,
        reasons=reasons,
        complexity=complexity,
        has_ready_material=comps.get("ready_materials", 0.0) > 0,
    )
    prereq_titles = [
        topics_by_id[pid].title
        for pid in prereqs_by_topic.get(rec.topic_id, [])
        if pid in topics_by_id
    ]
    unlock_titles = [
        topics_by_id[uid].title
        for uid in unlocks_by_topic.get(rec.topic_id, [])
        if uid in topics_by_id
    ]
    return RecommendationOut(
        id=rec.id,
        topic_id=rec.topic_id,
        topic_title=topic.title if topic else "Topic",
        material_id=rec.material_id,
        material_title=material_titles.get(rec.material_id) if rec.material_id else None,
        rec_type=RecType(rec.rec_type),
        rank=rec.rank,
        priority_score=float(rec.priority_score),
        priority_label=_priority_label(float(rec.priority_score), reasons),
        category_label=cat_label,
        complexity=complexity,
        estimated_minutes=est_minutes,
        next_action=next_action,
        prerequisite_titles=prereq_titles,
        unlocks_titles=unlock_titles,
        evidence_items=_build_evidence_items(topic=topic, comps=comps, reasons=reasons),
        material_exam_evidence=dict(topic.material_exam_evidence or {}) if topic else {},
        external_exam_evidence=dict(topic.external_exam_evidence or {}) if topic else {},
        reason_codes=reasons,
        explanation=rec.explanation,
        status=RecStatus(rec.status),
        generated_at=rec.generated_at,
        score_components=comps,
    )


def _load_prereq_maps(
    db: Session, topic_ids: list[uuid.UUID]
) -> tuple[dict[uuid.UUID, list[uuid.UUID]], dict[uuid.UUID, list[uuid.UUID]]]:
    prereqs: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    unlocks: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    if not topic_ids:
        return prereqs, unlocks
    for tid, pid in db.execute(
        select(TopicPrerequisite.topic_id, TopicPrerequisite.prerequisite_topic_id).where(
            TopicPrerequisite.topic_id.in_(topic_ids)
        )
    ).all():
        prereqs[tid].append(pid)
        unlocks[pid].append(tid)
    return prereqs, unlocks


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
        seen_topics: set[uuid.UUID] = set()
        deduped_rows: list[Recommendation] = []
        for r in rows:
            if r.topic_id not in seen_topics:
                seen_topics.add(r.topic_id)
                deduped_rows.append(r)
        rows = deduped_rows

    topics = list(db.execute(select(Topic).where(Topic.course_id == course_id)).scalars().all())
    topics_by_id = {t.id: t for t in topics}
    prereqs_by_topic, unlocks_by_topic = _load_prereq_maps(db, list(topics_by_id.keys()))

    mat_ids = [r.material_id for r in rows if r.material_id is not None]
    material_titles: dict[uuid.UUID, str] = {}
    if mat_ids:
        material_titles = {
            row[0]: str(row[1])
            for row in db.execute(
                select(Material.id, Material.title).where(Material.id.in_(mat_ids))
            ).all()
        }

    return RecommendationListOut(
        items=[
            _to_out(r, topics_by_id, material_titles, prereqs_by_topic, unlocks_by_topic)
            for r in rows
        ]
    )


def refresh_recommendations(
    db: Session,
    current_user: User,
    course_id: uuid.UUID,
    settings: Settings,
) -> RecommendationRefreshOut:
    """Recompute adaptive recommendations across Phases A/B/C (REC-2)."""
    course = _require_owned_course(db, current_user, course_id)
    now = datetime.now(UTC)
    today = now.date()

    db.execute(
        update(Recommendation)
        .where(
            Recommendation.user_id == current_user.id,
            Recommendation.course_id == course_id,
            Recommendation.status == RecStatus.ACTIVE.value,
        )
        .values(status=RecStatus.SUPERSEDED.value, acted_at=now)
    )

    all_topics = list(
        db.execute(
            select(Topic)
            .where(Topic.course_id == course_id)
            .order_by(Topic.position.asc(), Topic.created_at.asc())
        )
        .scalars()
        .all()
    )
    if not all_topics:
        db.commit()
        return RecommendationRefreshOut(batch_id=uuid.uuid4(), items=[])

    # Skip empty default "General" placeholder when meaningful topics exist,
    # or when no materials/topics exist at all yet.
    non_general = [
        t for t in all_topics if not (t.is_default and t.title.strip().lower() == "general")
    ]
    topics = non_general if non_general else all_topics
    topics_by_id = {t.id: t for t in all_topics}
    prereqs_by_topic, unlocks_by_topic = _load_prereq_maps(db, [t.id for t in all_topics])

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
    seen_ready_by_topic: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    ready_mats = list(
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
    )
    ready_by_id = {m.id: m for m in ready_mats}
    for mat in ready_mats:
        if mat.id not in seen_ready_by_topic[mat.topic_id]:
            ready_mats_by_topic[mat.topic_id].append(mat)
            seen_ready_by_topic[mat.topic_id].add(mat.id)
    for ch_tid, ch_mid in db.execute(
        select(DocumentChunk.topic_id, DocumentChunk.material_id).where(
            DocumentChunk.course_id == course_id,
            DocumentChunk.topic_id.is_not(None),
        )
    ).all():
        if (
            ch_tid is not None
            and ch_mid in ready_by_id
            and ch_mid not in seen_ready_by_topic[ch_tid]
        ):
            ready_mats_by_topic[ch_tid].append(ready_by_id[ch_mid])
            seen_ready_by_topic[ch_tid].add(ch_mid)
    for mat in ready_mats:
        raw_tids = (mat.classification_summary or {}).get("topic_ids")
        if isinstance(raw_tids, list):
            for raw_tid in raw_tids:
                try:
                    tid_val = uuid.UUID(str(raw_tid))
                except ValueError:
                    continue
                if mat.id not in seen_ready_by_topic[tid_val]:
                    ready_mats_by_topic[tid_val].append(mat)
                    seen_ready_by_topic[tid_val].add(mat.id)

    if (
        not non_general
        and not ready_mats
        and not mastery_by_topic
        and len(all_topics) == 1
        and all_topics[0].is_default
        and all_topics[0].title.strip().lower() == "general"
    ):
        db.commit()
        return RecommendationRefreshOut(batch_id=uuid.uuid4(), items=[])

    mistakes_by_topic: dict[uuid.UUID, int] = defaultdict(int)
    for tid in (
        db.execute(
            select(Question.topic_id)
            .join(AttemptAnswer, AttemptAnswer.question_id == Question.id)
            .join(QuizAttempt, QuizAttempt.id == AttemptAnswer.attempt_id)
            .join(Quiz, Quiz.id == QuizAttempt.quiz_id)
            .where(
                Quiz.course_id == course_id,
                QuizAttempt.user_id == current_user.id,
                QuizAttempt.status == AttemptStatus.SUBMITTED.value,
                AttemptAnswer.is_correct.is_(False),
            )
        )
        .scalars()
        .all()
    ):
        mistakes_by_topic[tid] += 1

    pending_tasks_by_topic: dict[uuid.UUID, int] = defaultdict(int)
    completed_tasks_by_topic: dict[uuid.UUID, int] = defaultdict(int)
    for tid, t_status in db.execute(
        select(StudyTask.topic_id, StudyTask.status)
        .join(StudyPlan, StudyPlan.id == StudyTask.plan_id)
        .where(
            StudyPlan.course_id == course_id,
            StudyPlan.user_id == current_user.id,
            StudyPlan.status == PlanStatus.ACTIVE.value,
        )
    ).all():
        if t_status == TaskStatus.PENDING.value:
            pending_tasks_by_topic[tid] += 1
        elif t_status == TaskStatus.COMPLETED.value:
            completed_tasks_by_topic[tid] += 1

    for tid, s_status in db.execute(
        select(GlobalStudySession.topic_id, GlobalStudySession.status).where(
            GlobalStudySession.course_id == course_id,
            GlobalStudySession.user_id == current_user.id,
        )
    ).all():
        if s_status in {TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value}:
            pending_tasks_by_topic[tid] += 1
        elif s_status == TaskStatus.COMPLETED.value:
            completed_tasks_by_topic[tid] += 1

    # Learning activity events (Study Partner questions, material views, last study time)
    sp_questions_by_topic: dict[uuid.UUID, int] = defaultdict(int)
    material_views_by_topic: dict[uuid.UUID, int] = defaultdict(int)
    last_activity_by_topic: dict[uuid.UUID, datetime] = {}
    for ev_topic_id, ev_type, ev_at in db.execute(
        select(LearningEvent.topic_id, LearningEvent.event_type, LearningEvent.occurred_at).where(
            LearningEvent.user_id == current_user.id,
            LearningEvent.course_id == course_id,
            LearningEvent.topic_id.is_not(None),
        )
    ).all():
        if ev_topic_id is None:
            continue
        ev_utc = ev_at.replace(tzinfo=UTC) if ev_at.tzinfo is None else ev_at.astimezone(UTC)
        prev_ev = last_activity_by_topic.get(ev_topic_id)
        if prev_ev is None or ev_utc > prev_ev:
            last_activity_by_topic[ev_topic_id] = ev_utc
        if ev_type == EventType.QUESTION_ASKED.value:
            sp_questions_by_topic[ev_topic_id] += 1
        elif ev_type == EventType.MATERIAL_VIEWED.value:
            material_views_by_topic[ev_topic_id] += 1

    prior_default = settings.mastery_prior_alpha / (
        settings.mastery_prior_alpha + settings.mastery_prior_beta
    )
    exam_days_left = (course.target_date - today).days if course.target_date is not None else None
    has_any_learning_history = bool(
        mastery_by_topic or sp_questions_by_topic or completed_tasks_by_topic
    )

    def _is_topic_covered(tid: uuid.UUID) -> bool:
        tm_p = mastery_by_topic.get(tid)
        if tm_p is not None and float(tm_p.mastery_score) >= settings.mastery_weak_threshold:
            return True
        return completed_tasks_by_topic.get(tid, 0) > 0 and tm_p is None

    scored: list[
        tuple[
            bool,  # suppressed_mastered
            float,  # priority_score
            int,  # complexity_rank
            int,  # idx
            Topic,
            Material | None,
            RecType,
            list[str],
            str,
            dict[str, float],
        ]
    ] = []

    for idx, topic in enumerate(topics):
        tm = mastery_by_topic.get(topic.id)
        attempts = tm.attempts_count if tm is not None else 0
        correct = tm.correct_count if tm is not None else 0
        accuracy = (correct / attempts) if attempts > 0 else 0.0
        mastery = float(tm.mastery_score) if tm is not None else prior_default
        weakness = max(0.0, 1.0 - mastery) if attempts > 0 else 0.0

        prereq_ids = prereqs_by_topic.get(topic.id, [])
        uncovered_prereq_titles = [
            topics_by_id[pid].title
            for pid in prereq_ids
            if pid in topics_by_id and not _is_topic_covered(pid)
        ]
        prereqs_satisfied = len(uncovered_prereq_titles) == 0

        if tm is not None and tm.last_attempt_at is not None:
            last_dt = (
                tm.last_attempt_at.replace(tzinfo=UTC)
                if tm.last_attempt_at.tzinfo is None
                else tm.last_attempt_at.astimezone(UTC)
            )
            days_since = max(0.0, (now - last_dt).total_seconds() / 86400.0)
            staleness = min(0.20, (days_since / 30.0) * 0.20)
        else:
            days_since = 0.0
            staleness = 0.0

        last_study_dt = last_activity_by_topic.get(topic.id)
        if tm is not None and tm.last_attempt_at is not None:
            tm_dt = (
                tm.last_attempt_at.replace(tzinfo=UTC)
                if tm.last_attempt_at.tzinfo is None
                else tm.last_attempt_at.astimezone(UTC)
            )
            if last_study_dt is None or tm_dt > last_study_dt:
                last_study_dt = tm_dt
        days_since_study = (
            max(0.0, (now - last_study_dt).total_seconds() / 86400.0)
            if last_study_dt is not None
            else 0.0
        )

        mistakes = mistakes_by_topic.get(topic.id, 0)
        mistake_penalty = min(0.15, mistakes * 0.03)
        sp_questions = sp_questions_by_topic.get(topic.id, 0)
        completed_tasks = completed_tasks_by_topic.get(topic.id, 0)
        pending_tasks = pending_tasks_by_topic.get(topic.id, 0)
        ready_mats = ready_mats_by_topic.get(topic.id, [])
        first_mat = ready_mats[0] if ready_mats else None

        comp_rank = _COMPLEXITY_ORDER.get(topic.complexity, 1)
        accessibility_bonus = 0.18 if comp_rank == 0 else (0.09 if comp_rank == 1 else 0.0)
        prereq_ready_bonus = 0.16 if prereqs_satisfied else -0.15
        exam_rel_bonus = 0.15 * float(topic.importance_score)
        exam_urgent = (
            exam_days_left is not None
            and 0 <= exam_days_left <= 14
            and topic.importance_score >= 0.6
            and mastery < settings.mastery_strong_threshold
        )
        exam_urgency_bonus = 0.20 if exam_urgent else 0.0

        pct = round(mastery * 100)
        acc_pct = round(accuracy * 100)
        suppressed_mastered = False
        blocked_by_prereq = False
        reasons: list[str] = []

        if attempts == 0:
            # Phase A (no learning history) vs Phase B/C (progressive unlocking)
            if not prereqs_satisfied:
                blocked_by_prereq = True
                reasons.extend(["unassessed_topic", "prerequisite_gap"])
                priority = max(0.10, round(0.30 + exam_rel_bonus, 4))
                rec_type = RecType.STUDY_MATERIAL
                explanation = (
                    f"{topic.title} builds on {', '.join(uncovered_prereq_titles[:2])}. "
                    "Cover those foundational topics before starting this one."
                )
            elif not has_any_learning_history:
                priority = max(
                    0.05,
                    min(
                        1.0,
                        round(
                            0.35
                            + accessibility_bonus
                            + prereq_ready_bonus
                            + exam_rel_bonus
                            + (0.10 if first_mat is not None else 0.0),
                            4,
                        ),
                    ),
                )
                rec_type = RecType.ASSESS_TOPIC if first_mat is not None else RecType.STUDY_MATERIAL
                reasons.append("start_here")
                if first_mat is not None:
                    explanation = (
                        f"Great place to begin ({topic.complexity} difficulty, "
                        f"about {topic.estimated_minutes} min) using {first_mat.title}."
                    )
                else:
                    explanation = (
                        f"Good foundational starting topic ({topic.complexity} difficulty, "
                        f"about {topic.estimated_minutes} min). Upload notes to unlock quizzes."
                    )
            else:
                # User has started learning in this course
                if prereqs_satisfied and prereq_ids:
                    reasons.append("unlocked_next")
                    if topic.complexity == "high":
                        reasons.append("challenge_topic")
                    priority = min(
                        1.0,
                        round(
                            0.55
                            + exam_rel_bonus
                            + exam_urgency_bonus
                            + (0.05 if sp_questions else 0.0),
                            4,
                        ),
                    )
                    rec_type = (
                        RecType.ASSESS_TOPIC if first_mat is not None else RecType.STUDY_MATERIAL
                    )
                    explanation = (
                        f"Prerequisites covered — you are ready to tackle {topic.title} "
                        f"({topic.complexity} difficulty, ~{topic.estimated_minutes} min)."
                    )
                else:
                    reasons.append("start_here")
                    priority = min(1.0, round(0.45 + accessibility_bonus + exam_rel_bonus, 4))
                    rec_type = (
                        RecType.ASSESS_TOPIC if first_mat is not None else RecType.STUDY_MATERIAL
                    )
                    explanation = (
                        f"Start studying {topic.title} ({topic.complexity} difficulty, "
                        f"~{topic.estimated_minutes} min) and try a short baseline quiz."
                    )
        elif mastery < settings.mastery_weak_threshold:
            priority = min(
                1.0,
                round(
                    0.55 * weakness
                    + 0.25
                    + (0.12 if not prereqs_satisfied else 0.0)
                    + staleness
                    + mistake_penalty
                    + exam_urgency_bonus,
                    4,
                ),
            )
            if not prereqs_satisfied:
                rec_type = RecType.REVIEW_TOPIC
                reasons.extend(["weak_mastery", "prerequisite_gap"])
                explanation = (
                    f"Your current score on {topic.title} is {pct}% ({acc_pct}% quiz accuracy). "
                    f"Reinforce {', '.join(uncovered_prereq_titles[:2])} first, "
                    "then revisit this topic."
                )
            else:
                rec_type = RecType.PRACTICE_QUIZ
                reasons.append("weak_mastery")
                explanation = (
                    f"Your mastery on {topic.title} is {pct}% "
                    f"({acc_pct}% across {attempts} attempt(s)). "
                    "Review your notes and practice to bring this into a confident range."
                )
        elif mastery < settings.mastery_strong_threshold:
            priority = min(
                1.0,
                round(
                    0.50 * weakness + 0.20 + staleness + mistake_penalty + exam_urgency_bonus,
                    4,
                ),
            )
            rec_type = RecType.PRACTICE_QUIZ
            reasons.append("developing_mastery")
            explanation = (
                f"You are making steady progress on {topic.title} "
                f"({pct}% mastery, {acc_pct}% accuracy). "
                "One more focused practice quiz can solidify this topic."
            )
        else:
            # Mastered topic: suppress unless stale (>= 14 days)
            is_stale = days_since >= 14.0
            suppressed_mastered = not is_stale
            priority = round(0.15 + staleness, 4)
            rec_type = RecType.REVIEW_TOPIC
            reasons.append("stale_mastery" if is_stale else "maintain_strong_mastery")
            explanation = (
                f"You have strong mastery on {topic.title} ({pct}%, {acc_pct}% accuracy). "
                + (
                    "It has been a while since you studied it — "
                    "a quick revision will keep it fresh."
                    if is_stale
                    else "No urgent study needed right now."
                )
            )

        if exam_urgent and "exam_urgent" not in reasons:
            reasons.append("exam_urgent")
        if mistakes > 0 and attempts > 0 and "recurring_mistakes" not in reasons:
            reasons.append("recurring_mistakes")
        if sp_questions > 0:
            explanation += f" You have explored this with {sp_questions} Study Partner question(s)."
        if pending_tasks > 0:
            explanation += f" {pending_tasks} session(s) already scheduled in your timetable."

        components = {
            "weakness": round(weakness, 4),
            "accuracy": round(accuracy, 4),
            "attempts_count": float(attempts),
            "ready_materials": float(len(ready_mats)),
            "prereq_gap": 0.20 if not prereqs_satisfied else 0.0,
            "staleness": round(staleness, 4),
            "days_since_study": round(days_since_study, 2),
            "mistake_signal": round(mistake_penalty, 4),
            "recent_mistakes": float(mistakes),
            "pending_plan_tasks": float(pending_tasks),
            "completed_tasks": float(completed_tasks),
            "study_partner_questions": float(sp_questions),
            "material_views": float(material_views_by_topic.get(topic.id, 0)),
            "importance_score": round(float(topic.importance_score), 4),
        }
        scored.append(
            (
                suppressed_mastered or blocked_by_prereq,
                priority,
                comp_rank,
                idx,
                topic,
                first_mat,
                rec_type,
                reasons,
                explanation,
                components,
            )
        )

    # Sort: non-suppressed first, then highest priority, then accessible complexity
    scored.sort(key=lambda item: (1 if item[0] else 0, -item[1], item[2], item[3]))
    # Keep non-suppressed curated items (up to _MAX_CURATED_RECOMMENDATIONS)
    non_suppressed = [item for item in scored if not item[0]]
    curated = (non_suppressed if non_suppressed else scored)[:_MAX_CURATED_RECOMMENDATIONS]

    batch_id = uuid.uuid4()
    created: list[Recommendation] = []
    material_titles: dict[uuid.UUID, str] = {}

    for rank, (
        _,
        priority,
        _,
        _,
        topic,
        rec_mat,
        rec_type,
        reasons,
        explanation,
        comps,
    ) in enumerate(curated, start=1):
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
        items=[
            _to_out(r, topics_by_id, material_titles, prereqs_by_topic, unlocks_by_topic)
            for r in created
        ],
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

    topics = list(db.execute(select(Topic).where(Topic.course_id == rec.course_id)).scalars().all())
    topics_by_id = {t.id: t for t in topics}
    prereqs_by_topic, unlocks_by_topic = _load_prereq_maps(db, list(topics_by_id.keys()))
    mat = db.get(Material, rec.material_id) if rec.material_id else None
    return _to_out(
        rec,
        topics_by_id,
        {rec.material_id: mat.title} if rec.material_id and mat else {},
        prereqs_by_topic,
        unlocks_by_topic,
    )
