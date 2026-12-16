"""Service layer for hybrid availability and global cross-subject timetable (Stage 4)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, time

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.enums import CourseStatus, EventType, TaskOrigin, TaskStatus
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.core.events import record_event
from app.modules.analytics.models import TopicMastery
from app.modules.courses.models import Course
from app.modules.courses.service import get_owned_course
from app.modules.planner.global_scheduler import (
    ExceptionSpec,
    GlobalScheduleResult,
    GlobalTopicCandidate,
    OccupiedSlotSpec,
    PlannerPreferencesSpec,
    WeeklyRuleSpec,
    build_global_schedule,
)
from app.modules.planner.global_schemas import (
    AvailabilityExceptionIn,
    AvailabilityExceptionOut,
    AvailabilityOverviewOut,
    GlobalAdjustIn,
    GlobalAdjustOut,
    GlobalScheduleGenerateIn,
    GlobalScheduleGenerateOut,
    GlobalSessionCreateIn,
    GlobalSessionListOut,
    GlobalSessionOut,
    GlobalSessionUpdateIn,
    PlannerPreferencesIn,
    PlannerPreferencesOut,
    UnscheduledTopicOut,
    WeeklyRuleOut,
    WeeklyRulesReplaceIn,
)
from app.modules.planner.models import (
    GlobalStudySession,
    UserAvailabilityException,
    UserAvailabilityRule,
    UserPlannerPreference,
)
from app.modules.topics.models import Topic, TopicPrerequisite
from app.modules.users.models import User


def _minutes_between(s: time, e: time) -> int:
    return (e.hour * 60 + e.minute) - (s.hour * 60 + s.minute)


def _ensure_preferences(db: Session, user: User) -> UserPlannerPreference:
    pref = db.get(UserPlannerPreference, user.id)
    if pref is None:
        pref = UserPlannerPreference(user_id=user.id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


def get_availability_overview(db: Session, user: User) -> AvailabilityOverviewOut:
    """Return user's preferences, recurring weekly rules, and date-specific exceptions."""
    pref = _ensure_preferences(db, user)
    rules = list(
        db.execute(
            select(UserAvailabilityRule)
            .where(UserAvailabilityRule.user_id == user.id)
            .order_by(UserAvailabilityRule.weekday.asc(), UserAvailabilityRule.start_time.asc())
        )
        .scalars()
        .all()
    )
    exceptions = list(
        db.execute(
            select(UserAvailabilityException)
            .where(UserAvailabilityException.user_id == user.id)
            .order_by(UserAvailabilityException.exception_date.asc())
        )
        .scalars()
        .all()
    )
    has_avail = bool(rules) or any(e.kind == "free_block" for e in exceptions)
    return AvailabilityOverviewOut(
        preferences=PlannerPreferencesOut.model_validate(pref),
        weekly_rules=[WeeklyRuleOut.model_validate(r) for r in rules],
        exceptions=[AvailabilityExceptionOut.model_validate(e) for e in exceptions],
        has_configured_availability=has_avail,
    )


def update_preferences(
    db: Session, user: User, payload: PlannerPreferencesIn
) -> PlannerPreferencesOut:
    pref = _ensure_preferences(db, user)
    pref.preferred_session_minutes = payload.preferred_session_minutes
    pref.min_session_minutes = payload.min_session_minutes
    pref.max_session_minutes = payload.max_session_minutes
    pref.break_minutes = payload.break_minutes
    pref.daily_max_minutes = payload.daily_max_minutes
    db.commit()
    db.refresh(pref)
    return PlannerPreferencesOut.model_validate(pref)


def replace_weekly_rules(
    db: Session, user: User, payload: WeeklyRulesReplaceIn
) -> list[WeeklyRuleOut]:
    db.execute(delete(UserAvailabilityRule).where(UserAvailabilityRule.user_id == user.id))
    rows = [
        UserAvailabilityRule(
            user_id=user.id,
            weekday=r.weekday,
            start_time=r.start_time,
            end_time=r.end_time,
        )
        for r in payload.rules
    ]
    db.add_all(rows)
    db.commit()
    for row in rows:
        db.refresh(row)
    return [WeeklyRuleOut.model_validate(r) for r in rows]


def add_availability_exception(
    db: Session, user: User, payload: AvailabilityExceptionIn
) -> AvailabilityExceptionOut:
    row = UserAvailabilityException(
        user_id=user.id,
        exception_date=payload.exception_date,
        kind=payload.kind.value,
        start_time=payload.start_time,
        end_time=payload.end_time,
        reason=payload.reason.strip() if payload.reason else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return AvailabilityExceptionOut.model_validate(row)


def delete_availability_exception(db: Session, user: User, exception_id: uuid.UUID) -> None:
    row = db.execute(
        select(UserAvailabilityException).where(
            UserAvailabilityException.id == exception_id,
            UserAvailabilityException.user_id == user.id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Availability exception not found.", code="exception_not_found")
    db.delete(row)
    db.commit()


def _hydrate_sessions(
    db: Session, user: User, rows: list[GlobalStudySession]
) -> list[GlobalSessionOut]:
    if not rows:
        return []
    course_ids = {r.course_id for r in rows}
    topic_ids = {r.topic_id for r in rows}
    course_titles = {
        r[0]: str(r[1])
        for r in db.execute(
            select(Course.id, Course.title).where(
                Course.id.in_(course_ids), Course.owner_id == user.id
            )
        ).all()
    }
    topic_titles = {
        r[0]: str(r[1])
        for r in db.execute(select(Topic.id, Topic.title).where(Topic.id.in_(topic_ids))).all()
    }
    out: list[GlobalSessionOut] = []
    for r in rows:
        out.append(
            GlobalSessionOut(
                id=r.id,
                course_id=r.course_id,
                course_title=course_titles.get(r.course_id, "Subject"),
                topic_id=r.topic_id,
                topic_title=topic_titles.get(r.topic_id, "Topic"),
                session_date=r.session_date,
                start_time=r.start_time,
                end_time=r.end_time,
                duration_minutes=r.duration_minutes,
                session_type=r.session_type,  # type: ignore[arg-type]
                status=r.status,  # type: ignore[arg-type]
                title=r.title,
                purpose=r.purpose,
                origin=r.origin,  # type: ignore[arg-type]
                completed_at=r.completed_at,
            )
        )
    return out


def list_global_sessions(
    db: Session,
    user: User,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    course_id: uuid.UUID | None = None,
    status_filter: str | None = None,
) -> GlobalSessionListOut:
    stmt = select(GlobalStudySession).where(GlobalStudySession.user_id == user.id)
    if start_date is not None:
        stmt = stmt.where(GlobalStudySession.session_date >= start_date)
    if end_date is not None:
        stmt = stmt.where(GlobalStudySession.session_date <= end_date)
    if course_id is not None:
        get_owned_course(db, user, course_id)
        stmt = stmt.where(GlobalStudySession.course_id == course_id)
    if status_filter is not None:
        stmt = stmt.where(GlobalStudySession.status == status_filter)
    rows = list(
        db.execute(
            stmt.order_by(
                GlobalStudySession.session_date.asc(), GlobalStudySession.start_time.asc()
            )
        )
        .scalars()
        .all()
    )
    return GlobalSessionListOut(items=_hydrate_sessions(db, user, rows))


def _run_global_scheduler(
    db: Session,
    user: User,
    *,
    start_date: date,
    end_date: date,
    course_ids: list[uuid.UUID] | None,
    occupied_sessions: list[GlobalStudySession],
) -> tuple[GlobalScheduleResult, dict[uuid.UUID, str], dict[uuid.UUID, str]]:
    avail = get_availability_overview(db, user)
    if not avail.has_configured_availability:
        raise ValidationFailedError(
            "Configure your weekly availability or a free time block "
            "before generating a timetable.",
            code="availability_not_configured",
        )

    course_stmt = select(Course).where(
        Course.owner_id == user.id, Course.status == CourseStatus.ACTIVE.value
    )
    if course_ids:
        unique_cids = list(dict.fromkeys(course_ids))
        owned_count = (
            db.execute(
                select(Course.id).where(Course.owner_id == user.id, Course.id.in_(unique_cids))
            )
            .scalars()
            .all()
        )
        if len(owned_count) != len(unique_cids):
            raise NotFoundError("One or more courses not found.", code="course_not_found")
        course_stmt = course_stmt.where(Course.id.in_(unique_cids))
    courses = list(db.execute(course_stmt.order_by(Course.created_at.asc())).scalars().all())
    if not courses:
        raise ValidationFailedError(
            "Create at least one active subject before generating a timetable.",
            code="no_subjects_for_planner",
        )

    c_ids = [c.id for c in courses]
    course_by_id = {c.id: c for c in courses}
    topics = list(
        db.execute(
            select(Topic)
            .where(Topic.course_id.in_(c_ids))
            .order_by(Topic.position.asc(), Topic.created_at.asc())
        )
        .scalars()
        .all()
    )
    # Skip empty default General topics if non-default exist in that course
    non_default_courses = {t.course_id for t in topics if not t.is_default}
    filtered_topics = [
        t
        for t in topics
        if not (
            t.is_default
            and t.title.strip().lower() == "general"
            and t.course_id in non_default_courses
        )
    ]
    if not filtered_topics:
        raise ValidationFailedError(
            "Add topics or upload materials before generating a timetable.",
            code="no_topics_for_planner",
        )

    t_ids = [t.id for t in filtered_topics]
    prereqs: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for tid, pid in db.execute(
        select(TopicPrerequisite.topic_id, TopicPrerequisite.prerequisite_topic_id).where(
            TopicPrerequisite.topic_id.in_(t_ids)
        )
    ).all():
        prereqs[tid].append(pid)

    mastery_map = {
        tm.topic_id: tm
        for tm in db.execute(
            select(TopicMastery).where(
                TopicMastery.user_id == user.id,
                TopicMastery.course_id.in_(c_ids),
            )
        )
        .scalars()
        .all()
    }

    completed_map = {
        tid: int(total_mins or 0)
        for tid, total_mins in db.execute(
            select(
                GlobalStudySession.topic_id,
                func.coalesce(func.sum(GlobalStudySession.duration_minutes), 0),
            )
            .where(
                GlobalStudySession.user_id == user.id,
                GlobalStudySession.status == TaskStatus.COMPLETED.value,
                GlobalStudySession.topic_id.in_(t_ids),
            )
            .group_by(GlobalStudySession.topic_id)
        ).all()
    }

    candidates: list[GlobalTopicCandidate] = []
    topic_titles: dict[uuid.UUID, str] = {}
    course_titles: dict[uuid.UUID, str] = {c.id: c.title for c in courses}
    for t in filtered_topics:
        topic_titles[t.id] = t.title
        c = course_by_id[t.course_id]
        tm = mastery_map.get(t.id)
        candidates.append(
            GlobalTopicCandidate(
                course_id=c.id,
                course_title=c.title,
                exam_date=c.target_date,
                topic_id=t.id,
                topic_title=t.title,
                complexity=t.complexity,
                importance_score=float(t.importance_score),
                estimated_minutes=int(t.estimated_minutes),
                mastery_score=float(tm.mastery_score) if tm else 0.5,
                attempts_count=tm.attempts_count if tm else 0,
                prerequisite_ids=tuple(prereqs.get(t.id, [])),
                completed_minutes=completed_map.get(t.id, 0),
            )
        )

    result = build_global_schedule(
        candidates,
        start_date=start_date,
        end_date=end_date,
        weekly_rules=[
            WeeklyRuleSpec(weekday=r.weekday, start_time=r.start_time, end_time=r.end_time)
            for r in avail.weekly_rules
        ],
        exceptions=[
            ExceptionSpec(
                exception_date=e.exception_date,
                kind=e.kind.value,
                start_time=e.start_time,
                end_time=e.end_time,
            )
            for e in avail.exceptions
        ],
        occupied=[
            OccupiedSlotSpec(
                session_date=s.session_date,
                start_time=s.start_time,
                end_time=s.end_time,
            )
            for s in occupied_sessions
        ],
        prefs=PlannerPreferencesSpec(
            preferred_session_minutes=avail.preferences.preferred_session_minutes,
            min_session_minutes=avail.preferences.min_session_minutes,
            max_session_minutes=avail.preferences.max_session_minutes,
            break_minutes=avail.preferences.break_minutes,
            daily_max_minutes=avail.preferences.daily_max_minutes,
        ),
    )
    return result, course_titles, topic_titles


def generate_global_timetable(
    db: Session, user: User, payload: GlobalScheduleGenerateIn
) -> GlobalScheduleGenerateOut:
    """Generate a unified global timetable across selected subjects."""
    if payload.replace_future_generated:
        db.execute(
            delete(GlobalStudySession).where(
                GlobalStudySession.user_id == user.id,
                GlobalStudySession.session_date >= payload.start_date,
                GlobalStudySession.origin == TaskOrigin.GENERATED.value,
                GlobalStudySession.status.in_([TaskStatus.PENDING.value, TaskStatus.SKIPPED.value]),
            )
        )
        db.flush()

    occupied = list(
        db.execute(
            select(GlobalStudySession).where(
                GlobalStudySession.user_id == user.id,
                GlobalStudySession.session_date >= payload.start_date,
                GlobalStudySession.session_date <= payload.end_date,
            )
        )
        .scalars()
        .all()
    )

    result, _, _ = _run_global_scheduler(
        db,
        user,
        start_date=payload.start_date,
        end_date=payload.end_date,
        course_ids=payload.course_ids,
        occupied_sessions=occupied,
    )

    rows = [
        GlobalStudySession(
            user_id=user.id,
            course_id=s.course_id,
            topic_id=s.topic_id,
            session_date=s.session_date,
            start_time=s.start_time,
            end_time=s.end_time,
            duration_minutes=s.duration_minutes,
            session_type=s.session_type.value,
            status=TaskStatus.PENDING.value,
            title=s.title[:255],
            purpose=s.purpose,
            origin=TaskOrigin.GENERATED.value,
        )
        for s in result.sessions
    ]
    db.add_all(rows)
    db.commit()
    for row in rows:
        db.refresh(row)

    return GlobalScheduleGenerateOut(
        sessions=_hydrate_sessions(db, user, rows),
        unscheduled=[
            UnscheduledTopicOut(
                course_id=u.course_id,
                course_title=u.course_title,
                topic_id=u.topic_id,
                topic_title=u.topic_title,
                remaining_minutes=u.remaining_minutes,
                reason=u.reason,
            )
            for u in result.unscheduled
        ],
        explanation=result.explanation,
    )


def adjust_global_timetable_from_today(
    db: Session, user: User, payload: GlobalAdjustIn
) -> GlobalAdjustOut:
    """Preserve completed/past sessions and recalculate future sessions across all subjects."""
    utc_today = datetime.now(UTC).date()
    if payload.start_date is not None:
        if abs((payload.start_date - utc_today).days) > 1:
            raise ValidationFailedError(
                "start_date must match your local calendar date.",
                code="invalid_adjust_window",
            )
        today = payload.start_date
    else:
        today = utc_today
    if payload.end_date < today:
        raise ValidationFailedError("end_date must be >= today.", code="invalid_adjust_window")

    all_user_sessions = list(
        db.execute(select(GlobalStudySession).where(GlobalStudySession.user_id == user.id))
        .scalars()
        .all()
    )
    completed_count = sum(1 for s in all_user_sessions if s.status == TaskStatus.COMPLETED.value)
    future_removable = [
        s
        for s in all_user_sessions
        if s.session_date >= today
        and s.origin == TaskOrigin.GENERATED.value
        and s.status == TaskStatus.PENDING.value
    ]
    preserved_future = [s for s in all_user_sessions if s not in future_removable]

    result, course_titles, topic_titles = _run_global_scheduler(
        db,
        user,
        start_date=today,
        end_date=payload.end_date,
        course_ids=payload.course_ids,
        occupied_sessions=preserved_future,
    )

    if payload.preview:
        preview_out = [
            GlobalSessionOut(
                id=uuid.uuid4(),
                course_id=s.course_id,
                course_title=course_titles.get(s.course_id, "Subject"),
                topic_id=s.topic_id,
                topic_title=topic_titles.get(s.topic_id, "Topic"),
                session_date=s.session_date,
                start_time=s.start_time,
                end_time=s.end_time,
                duration_minutes=s.duration_minutes,
                session_type=s.session_type,
                status=TaskStatus.PENDING,
                title=s.title[:255],
                purpose=s.purpose,
                origin=TaskOrigin.GENERATED,
                completed_at=None,
            )
            for s in result.sessions
        ]
        return GlobalAdjustOut(
            preview=True,
            preserved_completed_count=completed_count,
            removed_future_count=len(future_removable),
            added_sessions_count=len(preview_out),
            sessions=preview_out,
            unscheduled=[
                UnscheduledTopicOut(
                    course_id=u.course_id,
                    course_title=u.course_title,
                    topic_id=u.topic_id,
                    topic_title=u.topic_title,
                    remaining_minutes=u.remaining_minutes,
                    reason=u.reason,
                )
                for u in result.unscheduled
            ],
            explanation=(
                f"Preview: preserves {completed_count} completed session(s), replaces "
                f"{len(future_removable)} future generated session(s) with {len(preview_out)} "
                f"updated session(s). {result.explanation}"
            ),
        )

    for old in future_removable:
        db.delete(old)
    db.flush()

    rows = [
        GlobalStudySession(
            user_id=user.id,
            course_id=s.course_id,
            topic_id=s.topic_id,
            session_date=s.session_date,
            start_time=s.start_time,
            end_time=s.end_time,
            duration_minutes=s.duration_minutes,
            session_type=s.session_type.value,
            status=TaskStatus.PENDING.value,
            title=s.title[:255],
            purpose=s.purpose,
            origin=TaskOrigin.GENERATED.value,
        )
        for s in result.sessions
    ]
    db.add_all(rows)
    db.commit()
    for row in rows:
        db.refresh(row)

    return GlobalAdjustOut(
        preview=False,
        preserved_completed_count=completed_count,
        removed_future_count=len(future_removable),
        added_sessions_count=len(rows),
        sessions=_hydrate_sessions(db, user, rows),
        unscheduled=[
            UnscheduledTopicOut(
                course_id=u.course_id,
                course_title=u.course_title,
                topic_id=u.topic_id,
                topic_title=u.topic_title,
                remaining_minutes=u.remaining_minutes,
                reason=u.reason,
            )
            for u in result.unscheduled
        ],
        explanation=result.explanation,
    )


def _assert_no_session_overlap(
    db: Session,
    *,
    user_id: uuid.UUID,
    session_date: date,
    start_time: time,
    end_time: time,
    exclude_session_id: uuid.UUID | None = None,
) -> None:
    stmt = select(GlobalStudySession).where(
        GlobalStudySession.user_id == user_id,
        GlobalStudySession.session_date == session_date,
    )
    if exclude_session_id is not None:
        stmt = stmt.where(GlobalStudySession.id != exclude_session_id)
    for existing in db.execute(stmt).scalars().all():
        if start_time < existing.end_time and end_time > existing.start_time:
            raise ConflictError(
                f"Time slot overlaps with existing session '{existing.title}' "
                f"({existing.start_time.strftime('%H:%M')}–{existing.end_time.strftime('%H:%M')}).",
                code="session_overlap",
            )


def create_manual_session(
    db: Session, user: User, payload: GlobalSessionCreateIn
) -> GlobalSessionOut:
    course = db.execute(
        select(Course).where(Course.id == payload.course_id, Course.owner_id == user.id)
    ).scalar_one_or_none()
    if course is None:
        raise NotFoundError("Course not found.", code="course_not_found")
    topic = db.execute(
        select(Topic).where(Topic.id == payload.topic_id, Topic.course_id == course.id)
    ).scalar_one_or_none()
    if topic is None:
        raise NotFoundError("Topic not found.", code="topic_not_found")

    dur = _minutes_between(payload.start_time, payload.end_time)
    if dur < 5 or dur > 240:
        raise ValidationFailedError(
            "Session duration must be between 5 and 240 minutes.",
            code="invalid_duration",
        )
    _assert_no_session_overlap(
        db,
        user_id=user.id,
        session_date=payload.session_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
    )
    row = GlobalStudySession(
        user_id=user.id,
        course_id=course.id,
        topic_id=topic.id,
        session_date=payload.session_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        duration_minutes=dur,
        session_type=payload.session_type.value,
        status=TaskStatus.PENDING.value,
        title=payload.title.strip()[:255],
        purpose=payload.purpose.strip() if payload.purpose else None,
        origin=TaskOrigin.MANUAL.value,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _hydrate_sessions(db, user, [row])[0]


def update_global_session(
    db: Session, user: User, session_id: uuid.UUID, payload: GlobalSessionUpdateIn
) -> GlobalSessionOut:
    row = db.execute(
        select(GlobalStudySession).where(
            GlobalStudySession.id == session_id,
            GlobalStudySession.user_id == user.id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Study session not found.", code="session_not_found")

    new_date = payload.session_date or row.session_date
    new_start = payload.start_time or row.start_time
    new_end = payload.end_time or row.end_time
    if new_end <= new_start:
        raise ValidationFailedError("end_time must be after start_time.", code="invalid_time")
    dur = _minutes_between(new_start, new_end)
    if dur < 5 or dur > 240:
        raise ValidationFailedError(
            "Session duration must be between 5 and 240 minutes.",
            code="invalid_duration",
        )
    if (
        payload.session_date is not None
        or payload.start_time is not None
        or payload.end_time is not None
    ):
        _assert_no_session_overlap(
            db,
            user_id=user.id,
            session_date=new_date,
            start_time=new_start,
            end_time=new_end,
            exclude_session_id=row.id,
        )
        row.session_date = new_date
        row.start_time = new_start
        row.end_time = new_end
        row.duration_minutes = dur

    if payload.topic_id is not None:
        topic = db.execute(
            select(Topic).where(Topic.id == payload.topic_id, Topic.course_id == row.course_id)
        ).scalar_one_or_none()
        if topic is None:
            raise NotFoundError("Topic not found in this subject.", code="topic_not_found")
        row.topic_id = topic.id
    if payload.session_type is not None:
        row.session_type = payload.session_type.value
    if payload.title is not None:
        row.title = payload.title.strip()[:255]
    if payload.purpose is not None:
        row.purpose = payload.purpose.strip() or None
    if payload.status is not None:
        row.status = payload.status.value
        if payload.status == TaskStatus.COMPLETED:
            row.completed_at = datetime.now(UTC)
            record_event(
                db,
                user_id=user.id,
                course_id=row.course_id,
                topic_id=row.topic_id,
                event_type=EventType.STUDY_TASK_COMPLETED,
                entity_type="global_study_session",
                entity_id=row.id,
                payload={"duration_minutes": row.duration_minutes},
            )
        elif payload.status == TaskStatus.PENDING:
            row.completed_at = None

    db.commit()
    db.refresh(row)
    return _hydrate_sessions(db, user, [row])[0]


def delete_global_session(db: Session, user: User, session_id: uuid.UUID) -> None:
    row = db.execute(
        select(GlobalStudySession).where(
            GlobalStudySession.id == session_id,
            GlobalStudySession.user_id == user.id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Study session not found.", code="session_not_found")
    db.delete(row)
    db.commit()
