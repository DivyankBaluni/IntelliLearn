"""Analytics service: overview, per-topic mastery, history, activity, recompute (AN-1..5)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from app.ai.workflows.mastery import MasteryWorkflow
from app.core.config import Settings
from app.core.enums import AttemptStatus, Estimator
from app.core.errors import NotFoundError
from app.ml.baseline import TopicAnswerSample, classify_mastery_status, estimate_baseline_mastery
from app.modules.analytics.models import LearningEvent, TopicMastery
from app.modules.analytics.schemas import (
    AnalyticsActivityOut,
    AnalyticsHistoryOut,
    AnalyticsOverviewOut,
    DailyActivityOut,
    HistoryPointOut,
    RecomputeOut,
    TopicAnalyticsOut,
    WeakTopicOut,
)
from app.modules.courses.models import Course
from app.modules.materials.models import DocumentChunk, Material
from app.modules.quizzes.models import AttemptAnswer, Question, Quiz, QuizAttempt
from app.modules.topics.models import Topic
from app.modules.users.models import User


def _require_owned_course(db: Session, current_user: User, course_id: uuid.UUID) -> Course:
    course = db.execute(
        select(Course).where(Course.id == course_id, Course.owner_id == current_user.id)
    ).scalar_one_or_none()
    if course is None:
        raise NotFoundError("Course not found.", code="course_not_found")
    return course


def _compute_streak_days(activity_dates: set[date], today: date) -> int:
    if not activity_dates:
        return 0
    cursor = today if today in activity_dates else (today - timedelta(days=1))
    if cursor not in activity_dates:
        return 0
    streak = 0
    while cursor in activity_dates:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def get_overview(
    db: Session,
    current_user: User,
    course_id: uuid.UUID,
    settings: Settings,
) -> AnalyticsOverviewOut:
    """Return course analytics overview (AN-1)."""
    _require_owned_course(db, current_user, course_id)

    attempts_total = int(
        db.execute(
            select(func.count())
            .select_from(QuizAttempt)
            .join(Quiz, Quiz.id == QuizAttempt.quiz_id)
            .where(
                QuizAttempt.user_id == current_user.id,
                QuizAttempt.status == AttemptStatus.SUBMITTED.value,
                Quiz.course_id == course_id,
            )
        ).scalar_one()
        or 0
    )

    qa_row = db.execute(
        select(
            func.count(AttemptAnswer.id),
            func.coalesce(func.sum(cast(AttemptAnswer.is_correct, Integer)), 0),
        )
        .join(QuizAttempt, QuizAttempt.id == AttemptAnswer.attempt_id)
        .join(Quiz, Quiz.id == QuizAttempt.quiz_id)
        .where(
            QuizAttempt.user_id == current_user.id,
            QuizAttempt.status == AttemptStatus.SUBMITTED.value,
            Quiz.course_id == course_id,
        )
    ).one()
    questions_answered = int(qa_row[0] or 0)
    correct_total = int(qa_row[1] or 0)
    overall_accuracy = (
        round(correct_total / questions_answered, 4) if questions_answered > 0 else None
    )

    last_activity_at = db.execute(
        select(func.max(LearningEvent.occurred_at)).where(
            LearningEvent.user_id == current_user.id,
            LearningEvent.course_id == course_id,
        )
    ).scalar_one()

    event_timestamps = (
        db.execute(
            select(LearningEvent.occurred_at).where(
                LearningEvent.user_id == current_user.id,
                LearningEvent.course_id == course_id,
            )
        )
        .scalars()
        .all()
    )
    active_dates = {ts.astimezone(UTC).date() for ts in event_timestamps}
    streak_days = _compute_streak_days(active_dates, datetime.now(UTC).date())

    weak_rows = db.execute(
        select(Topic.id, Topic.title, TopicMastery.mastery_score)
        .join(TopicMastery, TopicMastery.topic_id == Topic.id)
        .where(
            Topic.course_id == course_id,
            TopicMastery.user_id == current_user.id,
            TopicMastery.attempts_count > 0,
            TopicMastery.mastery_score < settings.mastery_weak_threshold,
        )
        .order_by(TopicMastery.mastery_score.asc(), Topic.title.asc())
    ).all()
    weak_topics = [
        WeakTopicOut(topic_id=tid, title=title, mastery=float(score))
        for tid, title, score in weak_rows
    ]

    return AnalyticsOverviewOut(
        attempts_total=attempts_total,
        questions_answered=questions_answered,
        overall_accuracy=overall_accuracy,
        last_activity_at=last_activity_at,
        weak_topics=weak_topics,
        streak_days=streak_days,
    )


def get_topics_analytics(
    db: Session,
    current_user: User,
    course_id: uuid.UUID,
    settings: Settings,
) -> list[TopicAnalyticsOut]:
    """Return per-topic mastery and classification (AN-2)."""
    _require_owned_course(db, current_user, course_id)

    topics = list(
        db.execute(
            select(Topic)
            .where(Topic.course_id == course_id)
            .order_by(Topic.position.asc(), Topic.created_at.asc())
        )
        .scalars()
        .all()
    )
    mastery_by_topic = {
        row.topic_id: row
        for row in db.execute(
            select(TopicMastery).where(
                TopicMastery.user_id == current_user.id,
                TopicMastery.course_id == course_id,
            )
        )
        .scalars()
        .all()
    }
    used_material_tids = {
        *(
            db.execute(
                select(Material.topic_id).where(
                    Material.course_id == course_id,
                    Material.status == "ready",
                )
            )
            .scalars()
            .all()
        ),
        *(
            db.execute(
                select(DocumentChunk.topic_id).where(
                    DocumentChunk.course_id == course_id, DocumentChunk.topic_id.is_not(None)
                )
            )
            .scalars()
            .all()
        ),
    }
    has_non_default = any(not t.is_default for t in topics)

    prior_default = round(
        settings.mastery_prior_alpha / (settings.mastery_prior_alpha + settings.mastery_prior_beta),
        4,
    )
    out: list[TopicAnalyticsOut] = []
    for topic in topics:
        tm = mastery_by_topic.get(topic.id)
        if (
            has_non_default
            and topic.is_default
            and topic.title.strip().lower() == "general"
            and (tm is None or tm.attempts_count == 0)
            and topic.id not in used_material_tids
        ):
            continue
        if tm is None:
            out.append(
                TopicAnalyticsOut(
                    topic_id=topic.id,
                    title=topic.title,
                    mastery_score=prior_default,
                    confidence=0.0,
                    attempts_count=0,
                    correct_count=0,
                    last_attempt_at=None,
                    status="unassessed",
                    estimator=Estimator.BASELINE_BETA_DECAY_V1.value,
                    model_version=None,
                )
            )
        else:
            score = float(tm.mastery_score)
            out.append(
                TopicAnalyticsOut(
                    topic_id=topic.id,
                    title=topic.title,
                    mastery_score=score,
                    confidence=float(tm.confidence),
                    attempts_count=tm.attempts_count,
                    correct_count=tm.correct_count,
                    last_attempt_at=tm.last_attempt_at,
                    status=classify_mastery_status(
                        attempts_count=tm.attempts_count,
                        mastery_score=score,
                        weak_threshold=settings.mastery_weak_threshold,
                        strong_threshold=settings.mastery_strong_threshold,
                    ),
                    estimator=tm.estimator,
                    model_version=None,
                )
            )
    return out


def get_history(
    db: Session,
    current_user: User,
    course_id: uuid.UUID,
    settings: Settings,
    *,
    topic_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> AnalyticsHistoryOut:
    """Return accuracy and baseline-mastery progression over submitted attempts (AN-3)."""
    _require_owned_course(db, current_user, course_id)

    stmt = (
        select(
            QuizAttempt.id,
            QuizAttempt.submitted_at,
            Question.topic_id,
            AttemptAnswer.is_correct,
            AttemptAnswer.answered_at,
        )
        .join(Quiz, Quiz.id == QuizAttempt.quiz_id)
        .join(AttemptAnswer, AttemptAnswer.attempt_id == QuizAttempt.id)
        .join(Question, Question.id == AttemptAnswer.question_id)
        .where(
            QuizAttempt.user_id == current_user.id,
            QuizAttempt.status == AttemptStatus.SUBMITTED.value,
            QuizAttempt.submitted_at.is_not(None),
            Quiz.course_id == course_id,
        )
        .order_by(QuizAttempt.submitted_at.asc(), AttemptAnswer.answered_at.asc())
    )
    if topic_id is not None:
        topic_exists = db.execute(
            select(Topic.id).where(Topic.id == topic_id, Topic.course_id == course_id)
        ).scalar_one_or_none()
        if topic_exists is None:
            raise NotFoundError("Topic not found.", code="topic_not_found")
        stmt = stmt.where(Question.topic_id == topic_id)

    rows = db.execute(stmt).all()

    grouped: dict[tuple[uuid.UUID, uuid.UUID], tuple[datetime, list[TopicAnswerSample]]] = {}
    for attempt_id, submitted_at, tid, is_correct, answered_at in rows:
        if submitted_at is None:
            continue
        key = (attempt_id, tid)
        if key not in grouped:
            grouped[key] = (submitted_at, [])
        grouped[key][1].append(
            TopicAnswerSample(is_correct=bool(is_correct), answered_at=answered_at)
        )

    cumulative_by_topic: dict[uuid.UUID, list[TopicAnswerSample]] = defaultdict(list)
    points: list[HistoryPointOut] = []

    ordered = sorted(grouped.items(), key=lambda item: item[1][0])
    for (attempt_id, tid), (submitted_at, attempt_samples) in ordered:
        cumulative_by_topic[tid].extend(attempt_samples)
        est = estimate_baseline_mastery(
            cumulative_by_topic[tid],
            as_of=submitted_at,
            half_life_days=settings.mastery_half_life_days,
            prior_alpha=settings.mastery_prior_alpha,
            prior_beta=settings.mastery_prior_beta,
            min_attempts_confident=settings.mastery_min_attempts_confident,
        )
        sub_day = submitted_at.astimezone(UTC).date()
        if date_from is not None and sub_day < date_from:
            continue
        if date_to is not None and sub_day > date_to:
            continue
        correct = sum(1 for s in attempt_samples if s.is_correct)
        acc = round(correct / len(attempt_samples), 4)
        points.append(
            HistoryPointOut(
                attempt_id=attempt_id,
                submitted_at=submitted_at,
                topic_id=tid,
                accuracy=acc,
                mastery_after=est.mastery_score,
            )
        )

    return AnalyticsHistoryOut(points=points[-500:])


def get_activity(
    db: Session,
    current_user: User,
    course_id: uuid.UUID,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
) -> AnalyticsActivityOut:
    """Return daily counts of learning events by event_type (AN-4)."""
    _require_owned_course(db, current_user, course_id)

    end_day = date_to or datetime.now(UTC).date()
    start_day = date_from or (end_day - timedelta(days=29))
    if (end_day - start_day).days > 180:
        start_day = end_day - timedelta(days=180)

    start_dt = datetime.combine(start_day, datetime.min.time(), tzinfo=UTC)
    end_dt = datetime.combine(end_day + timedelta(days=1), datetime.min.time(), tzinfo=UTC)

    rows = db.execute(
        select(LearningEvent.occurred_at, LearningEvent.event_type).where(
            LearningEvent.user_id == current_user.id,
            LearningEvent.course_id == course_id,
            LearningEvent.occurred_at >= start_dt,
            LearningEvent.occurred_at < end_dt,
        )
    ).all()

    counts: dict[date, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for occurred_at, ev_type in rows:
        day = occurred_at.astimezone(UTC).date()
        counts[day][ev_type] += 1

    days: list[DailyActivityOut] = []
    cursor = start_day
    while cursor <= end_day:
        by_type = dict(counts.get(cursor, {}))
        days.append(DailyActivityOut(day=cursor, total=sum(by_type.values()), by_type=by_type))
        cursor += timedelta(days=1)

    return AnalyticsActivityOut(days=days)


def recompute_course_mastery(
    db: Session,
    current_user: User,
    course_id: uuid.UUID,
    settings: Settings,
) -> RecomputeOut:
    """Recompute mastery for all topics in a course from stored attempts (AN-5)."""
    _require_owned_course(db, current_user, course_id)
    topic_ids = list(
        db.execute(select(Topic.id).where(Topic.course_id == course_id)).scalars().all()
    )
    deltas = MasteryWorkflow().recompute_topics(
        db,
        user_id=current_user.id,
        course_id=course_id,
        topic_ids=topic_ids,
        settings=settings,
    )
    db.commit()
    return RecomputeOut(recomputed=len(deltas))
