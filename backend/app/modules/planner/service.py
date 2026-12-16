"""Study planner service (PLN-1..9)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Mapping
from datetime import UTC, date, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import (
    EventType,
    MaterialStatus,
    PlanMethod,
    PlanStatus,
    TaskOrigin,
    TaskStatus,
)
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.core.events import record_event
from app.core.pagination import PageOut
from app.modules.analytics.models import TopicMastery
from app.modules.courses.models import Course
from app.modules.materials.models import DocumentChunk, Material
from app.modules.planner.models import StudyPlan, StudyTask
from app.modules.planner.scheduler import (
    TopicScheduleCandidate,
    build_schedule,
    collect_study_days,
)
from app.modules.planner.schemas import (
    PlanProgressOut,
    StudyPlanAdjustIn,
    StudyPlanCreate,
    StudyPlanDetailOut,
    StudyPlanSummaryOut,
    StudyPlanUpdate,
    StudyTaskCreate,
    StudyTaskOut,
    StudyTaskUpdate,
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


def _require_owned_plan(db: Session, current_user: User, plan_id: uuid.UUID) -> StudyPlan:
    plan = db.execute(
        select(StudyPlan).where(StudyPlan.id == plan_id, StudyPlan.user_id == current_user.id)
    ).scalar_one_or_none()
    if plan is None:
        raise NotFoundError("Study plan not found.", code="study_plan_not_found")
    return plan


def _require_owned_task(db: Session, current_user: User, task_id: uuid.UUID) -> StudyTask:
    task = db.execute(
        select(StudyTask).where(StudyTask.id == task_id, StudyTask.user_id == current_user.id)
    ).scalar_one_or_none()
    if task is None:
        raise NotFoundError("Study task not found.", code="study_task_not_found")
    return task


def _build_plan_detail(db: Session, plan: StudyPlan) -> StudyPlanDetailOut:
    tasks = list(
        db.execute(
            select(StudyTask)
            .where(StudyTask.plan_id == plan.id)
            .order_by(
                StudyTask.due_date.asc(),
                StudyTask.position.asc(),
                StudyTask.created_at.asc(),
            )
        )
        .scalars()
        .all()
    )
    completed = sum(1 for t in tasks if t.status == TaskStatus.COMPLETED.value)
    summary = StudyPlanSummaryOut.model_validate(plan)
    return StudyPlanDetailOut(
        **summary.model_dump(),
        params=dict(plan.params or {}),
        tasks=[StudyTaskOut.model_validate(t) for t in tasks],
        progress=PlanProgressOut(completed=completed, total=len(tasks)),
    )


def _gather_candidates(
    db: Session,
    *,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
    topic_ids: list[uuid.UUID] | None,
    topic_priorities: Mapping[uuid.UUID, int] | None,
    topic_difficulties: Mapping[uuid.UUID, str] | None,
    settings: Settings,
) -> list[TopicScheduleCandidate]:
    stmt = (
        select(Topic)
        .where(Topic.course_id == course_id)
        .order_by(Topic.position.asc(), Topic.created_at.asc())
    )
    if topic_ids:
        stmt = stmt.where(Topic.id.in_(topic_ids))
    topics = list(db.execute(stmt).scalars().all())
    if topic_ids and len(topics) != len(set(topic_ids)):
        raise NotFoundError("One or more topics not found.", code="topic_not_found")
    if not topic_ids and any(not t.is_default for t in topics):
        topics = [t for t in topics if not (t.is_default and t.title.strip().lower() == "general")]

    if not topics:
        return []

    tids = [t.id for t in topics]
    mastery_by_topic = {
        tm.topic_id: tm
        for tm in db.execute(
            select(TopicMastery).where(
                TopicMastery.user_id == user_id,
                TopicMastery.topic_id.in_(tids),
            )
        )
        .scalars()
        .all()
    }
    mats_by_topic: dict[uuid.UUID, list[Material]] = defaultdict(list)
    seen_mat_by_topic: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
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
    mat_by_id = {m.id: m for m in ready_mats}
    for m in ready_mats:
        if m.topic_id in tids and m.id not in seen_mat_by_topic[m.topic_id]:
            mats_by_topic[m.topic_id].append(m)
            seen_mat_by_topic[m.topic_id].add(m.id)
    for ch_tid, ch_mid in db.execute(
        select(DocumentChunk.topic_id, DocumentChunk.material_id).where(
            DocumentChunk.course_id == course_id,
            DocumentChunk.topic_id.in_(tids),
        )
    ).all():
        if ch_tid is not None and ch_mid in mat_by_id and ch_mid not in seen_mat_by_topic[ch_tid]:
            mats_by_topic[ch_tid].append(mat_by_id[ch_mid])
            seen_mat_by_topic[ch_tid].add(ch_mid)

    prereqs_by_topic: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for tid, pid in db.execute(
        select(TopicPrerequisite.topic_id, TopicPrerequisite.prerequisite_topic_id).where(
            TopicPrerequisite.topic_id.in_(tids)
        )
    ).all():
        prereqs_by_topic[tid].append(pid)

    prior_default = settings.mastery_prior_alpha / (
        settings.mastery_prior_alpha + settings.mastery_prior_beta
    )

    prio_map = topic_priorities or {}
    diff_map = topic_difficulties or {}
    candidates: list[TopicScheduleCandidate] = []
    for t in topics:
        tm = mastery_by_topic.get(t.id)
        ready_mats = mats_by_topic.get(t.id, [])
        raw_prio = prio_map.get(t.id, 2)
        prio = max(1, min(3, int(raw_prio)))
        diff = diff_map.get(t.id, "medium")
        if diff not in {"easy", "medium", "hard"}:
            diff = "medium"
        candidates.append(
            TopicScheduleCandidate(
                topic_id=t.id,
                title=t.title,
                mastery_score=float(tm.mastery_score) if tm else prior_default,
                attempts_count=tm.attempts_count if tm else 0,
                has_ready_material=bool(ready_mats),
                first_material_id=ready_mats[0].id if ready_mats else None,
                prerequisite_ids=tuple(prereqs_by_topic.get(t.id, [])),
                priority=prio,
                difficulty=diff,
            )
        )
    return candidates


def create_study_plan(
    db: Session,
    current_user: User,
    course_id: uuid.UUID,
    payload: StudyPlanCreate,
    settings: Settings,
) -> StudyPlanDetailOut:
    """Create and schedule a new active study plan (PLN-1)."""
    course = _require_owned_course(db, current_user, course_id)

    if payload.end_date < payload.start_date or (payload.end_date - payload.start_date).days > 120:
        raise ValidationFailedError(
            "Study plan window must have end_date >= start_date and at most 120 days.",
            code="invalid_window",
        )
    if payload.exam_date is not None and payload.exam_date < payload.start_date:
        raise ValidationFailedError(
            "Exam date must be on or after start_date.",
            code="invalid_exam_date",
        )

    existing_active = db.execute(
        select(StudyPlan).where(
            StudyPlan.user_id == current_user.id,
            StudyPlan.course_id == course_id,
            StudyPlan.status == PlanStatus.ACTIVE.value,
        )
    ).scalar_one_or_none()
    if existing_active is not None:
        raise ConflictError(
            "An active study plan already exists for this course.",
            code="active_plan_exists",
            details={"plan_id": str(existing_active.id)},
        )

    today = payload.today or datetime.now(UTC).date()
    effective_start = max(payload.start_date, today)
    study_days = collect_study_days(
        start_date=effective_start,
        end_date=payload.end_date,
        study_weekdays=payload.study_weekdays,
    )
    if not study_days or (
        payload.exam_date is not None and not any(d <= payload.exam_date for d in study_days)
    ):
        raise ValidationFailedError(
            "No study days fall within the requested window and weekdays before exam_date.",
            code="no_study_days",
        )

    candidates = _gather_candidates(
        db,
        user_id=current_user.id,
        course_id=course_id,
        topic_ids=payload.topic_ids,
        topic_priorities=payload.topic_priorities,
        topic_difficulties=payload.topic_difficulties,
        settings=settings,
    )
    if not candidates:
        raise ConflictError(
            "No topics available to plan in this course.",
            code="nothing_to_plan",
        )

    specs = build_schedule(
        candidates,
        study_days=study_days,
        daily_minutes=payload.daily_minutes,
        weak_threshold=settings.mastery_weak_threshold,
        strong_threshold=settings.mastery_strong_threshold,
        exam_date=payload.exam_date,
    )
    if not specs:
        raise ConflictError("No study tasks could be generated.", code="nothing_to_plan")

    plan = StudyPlan(
        user_id=current_user.id,
        course_id=course_id,
        title=(payload.title.strip() if payload.title else f"{course.title} Study Plan")[:200],
        start_date=payload.start_date,
        end_date=payload.end_date,
        status=PlanStatus.ACTIVE.value,
        generation_method=PlanMethod.RULE_BASED.value,
        params={
            "daily_minutes": payload.daily_minutes,
            "study_weekdays": sorted({d for d in payload.study_weekdays if 0 <= d <= 6}),
            "topic_ids": [str(tid) for tid in (payload.topic_ids or [])],
            "topic_priorities": {
                str(k): max(1, min(3, int(v))) for k, v in (payload.topic_priorities or {}).items()
            },
            "topic_difficulties": {
                str(k): str(v) for k, v in (payload.topic_difficulties or {}).items()
            },
            "exam_date": payload.exam_date.isoformat() if payload.exam_date else None,
        },
    )
    db.add(plan)
    db.flush()

    for spec in specs:
        db.add(
            StudyTask(
                plan_id=plan.id,
                user_id=current_user.id,
                topic_id=spec.topic_id,
                material_id=spec.material_id,
                title=spec.title[:255],
                description=spec.description,
                task_type=spec.task_type.value,
                due_date=spec.due_date,
                estimated_minutes=max(5, min(240, spec.estimated_minutes)),
                status=TaskStatus.PENDING.value,
                position=spec.position,
                origin=TaskOrigin.GENERATED.value,
            )
        )

    record_event(
        db,
        user_id=current_user.id,
        course_id=course_id,
        event_type=EventType.STUDY_PLAN_CREATED,
        entity_type="study_plan",
        entity_id=plan.id,
        payload={"tasks": len(specs)},
    )
    db.commit()
    db.refresh(plan)
    return _build_plan_detail(db, plan)


def list_study_plans(
    db: Session,
    current_user: User,
    course_id: uuid.UUID,
    *,
    limit: int = 20,
    offset: int = 0,
) -> PageOut[StudyPlanSummaryOut]:
    """List study plans for an owned course (PLN-2)."""
    _require_owned_course(db, current_user, course_id)
    base = select(StudyPlan).where(
        StudyPlan.course_id == course_id,
        StudyPlan.user_id == current_user.id,
    )
    total = int(db.execute(select(func.count()).select_from(base.subquery())).scalar_one() or 0)
    rows = (
        db.execute(base.order_by(StudyPlan.created_at.desc()).limit(limit).offset(offset))
        .scalars()
        .all()
    )
    return PageOut[StudyPlanSummaryOut](
        items=[StudyPlanSummaryOut.model_validate(p) for p in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_study_plan(
    db: Session,
    current_user: User,
    plan_id: uuid.UUID,
) -> StudyPlanDetailOut:
    """Get a single study plan with ordered tasks and progress (PLN-3)."""
    plan = _require_owned_plan(db, current_user, plan_id)
    return _build_plan_detail(db, plan)


def update_study_plan(
    db: Session,
    current_user: User,
    plan_id: uuid.UUID,
    payload: StudyPlanUpdate,
) -> StudyPlanDetailOut:
    """Update plan title or status (PLN-4)."""
    plan = _require_owned_plan(db, current_user, plan_id)
    if payload.title is not None:
        plan.title = payload.title.strip()
    if payload.status is not None:
        plan.status = payload.status
    db.commit()
    db.refresh(plan)
    return _build_plan_detail(db, plan)


def delete_study_plan(db: Session, current_user: User, plan_id: uuid.UUID) -> None:
    """Delete a study plan and its tasks (PLN-5)."""
    plan = _require_owned_plan(db, current_user, plan_id)
    db.delete(plan)
    db.commit()


def adjust_study_plan(
    db: Session,
    current_user: User,
    plan_id: uuid.UUID,
    payload: StudyPlanAdjustIn,
    settings: Settings,
) -> StudyPlanDetailOut:
    """Re-plan pending tasks from today onward, leaving completed tasks untouched (PLN-6)."""
    plan = _require_owned_plan(db, current_user, plan_id)
    if plan.status != PlanStatus.ACTIVE.value:
        raise ConflictError("Only active study plans can be adjusted.", code="plan_not_active")

    raw_params = plan.params or {}
    raw_dm = raw_params.get("daily_minutes", 60)
    daily_minutes = int(raw_dm) if isinstance(raw_dm, int | float | str) else 60
    raw_weekdays = raw_params.get("study_weekdays")
    study_weekdays = (
        [int(d) for d in raw_weekdays]
        if isinstance(raw_weekdays, list) and raw_weekdays
        else [0, 1, 2, 3, 4]
    )
    raw_tids = raw_params.get("topic_ids")
    topic_ids = (
        [uuid.UUID(str(tid)) for tid in raw_tids]
        if isinstance(raw_tids, list) and raw_tids
        else None
    )

    raw_exam = raw_params.get("exam_date")
    exam_date = (
        date.fromisoformat(str(raw_exam)) if isinstance(raw_exam, str) and raw_exam else None
    )

    effective_start = max(plan.start_date, payload.today)
    study_days = collect_study_days(
        start_date=effective_start,
        end_date=plan.end_date,
        study_weekdays=study_weekdays,
    )
    if not study_days or (exam_date is not None and not any(d <= exam_date for d in study_days)):
        raise ValidationFailedError(
            "No study days remaining before exam_date / plan end_date.",
            code="no_study_days",
        )

    db.execute(
        delete(StudyTask).where(
            StudyTask.plan_id == plan.id,
            StudyTask.status == TaskStatus.PENDING.value,
        )
    )
    kept_tasks = list(
        db.execute(select(StudyTask).where(StudyTask.plan_id == plan.id)).scalars().all()
    )
    kept_keys_on_day = {(t.topic_id, t.task_type, t.title, t.due_date) for t in kept_tasks}
    kept_topics_on_day = {(t.topic_id, t.due_date) for t in kept_tasks}
    kept_pos_on_day: dict[date, int] = {}
    for t in kept_tasks:
        kept_pos_on_day[t.due_date] = max(kept_pos_on_day.get(t.due_date, 0), t.position + 1)

    raw_prios = raw_params.get("topic_priorities")
    topic_priorities = (
        {uuid.UUID(str(k)): int(v) for k, v in raw_prios.items()}
        if isinstance(raw_prios, dict)
        else None
    )
    raw_diffs = raw_params.get("topic_difficulties")
    topic_difficulties = (
        {uuid.UUID(str(k)): str(v) for k, v in raw_diffs.items()}
        if isinstance(raw_diffs, dict)
        else None
    )

    candidates = _gather_candidates(
        db,
        user_id=current_user.id,
        course_id=plan.course_id,
        topic_ids=topic_ids,
        topic_priorities=topic_priorities,
        topic_difficulties=topic_difficulties,
        settings=settings,
    )
    specs = build_schedule(
        candidates,
        study_days=study_days,
        daily_minutes=daily_minutes,
        weak_threshold=settings.mastery_weak_threshold,
        strong_threshold=settings.mastery_strong_threshold,
        exam_date=exam_date,
    )

    active_adjust_days = (
        [d for d in study_days if d <= exam_date] if exam_date is not None else study_days
    ) or study_days

    added_specs = 0
    for spec in specs:
        target_day = spec.due_date
        if (spec.topic_id, target_day) in kept_topics_on_day:
            next_day = next(
                (
                    d
                    for d in active_adjust_days
                    if d > target_day and (spec.topic_id, d) not in kept_topics_on_day
                ),
                None,
            )
            if next_day is None:
                continue
            target_day = next_day

        key = (spec.topic_id, spec.task_type.value, spec.title[:255], target_day)
        if key in kept_keys_on_day:
            continue
        kept_keys_on_day.add(key)
        kept_topics_on_day.add((spec.topic_id, target_day))
        pos = kept_pos_on_day.get(target_day, 0)
        kept_pos_on_day[target_day] = pos + 1
        added_specs += 1
        db.add(
            StudyTask(
                plan_id=plan.id,
                user_id=current_user.id,
                topic_id=spec.topic_id,
                material_id=spec.material_id,
                title=spec.title[:255],
                description=spec.description,
                task_type=spec.task_type.value,
                due_date=target_day,
                estimated_minutes=max(5, min(240, spec.estimated_minutes)),
                status=TaskStatus.PENDING.value,
                position=pos,
                origin=TaskOrigin.GENERATED.value,
            )
        )

    plan.last_adjusted_at = datetime.now(UTC)
    record_event(
        db,
        user_id=current_user.id,
        course_id=plan.course_id,
        event_type=EventType.STUDY_PLAN_ADJUSTED,
        entity_type="study_plan",
        entity_id=plan.id,
        payload={"today": payload.today.isoformat(), "regenerated_tasks": added_specs},
    )
    db.commit()
    db.refresh(plan)
    return _build_plan_detail(db, plan)


def add_manual_task(
    db: Session,
    current_user: User,
    plan_id: uuid.UUID,
    payload: StudyTaskCreate,
) -> StudyTaskOut:
    """Add a manual task inside the plan window (PLN-7)."""
    plan = _require_owned_plan(db, current_user, plan_id)
    if payload.due_date < plan.start_date or payload.due_date > plan.end_date:
        raise ValidationFailedError(
            "Task due_date must fall within the study plan window.",
            code="invalid_due_date",
        )
    topic = db.execute(
        select(Topic).where(Topic.id == payload.topic_id, Topic.course_id == plan.course_id)
    ).scalar_one_or_none()
    if topic is None:
        raise NotFoundError("Topic not found.", code="topic_not_found")
    if payload.material_id is not None:
        mat = db.execute(
            select(Material).where(
                Material.id == payload.material_id,
                Material.course_id == plan.course_id,
            )
        ).scalar_one_or_none()
        if mat is None:
            raise NotFoundError("Material not found.", code="material_not_found")

    max_pos = int(
        db.execute(
            select(func.coalesce(func.max(StudyTask.position), -1)).where(
                StudyTask.plan_id == plan.id,
                StudyTask.due_date == payload.due_date,
            )
        ).scalar_one()
    )
    task = StudyTask(
        plan_id=plan.id,
        user_id=current_user.id,
        topic_id=payload.topic_id,
        material_id=payload.material_id,
        title=payload.title.strip(),
        description=payload.description.strip() if payload.description else None,
        task_type=payload.task_type.value,
        due_date=payload.due_date,
        estimated_minutes=payload.estimated_minutes,
        status=TaskStatus.PENDING.value,
        position=max_pos + 1,
        origin=TaskOrigin.MANUAL.value,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return StudyTaskOut.model_validate(task)


def update_task(
    db: Session,
    current_user: User,
    task_id: uuid.UUID,
    payload: StudyTaskUpdate,
) -> StudyTaskOut:
    """Update a study task and record completion/skip events (PLN-8)."""
    task = _require_owned_task(db, current_user, task_id)
    plan = _require_owned_plan(db, current_user, task.plan_id)

    if payload.due_date is not None:
        if payload.due_date < plan.start_date or payload.due_date > plan.end_date:
            raise ValidationFailedError(
                "Task due_date must fall within the study plan window.",
                code="invalid_due_date",
            )
        task.due_date = payload.due_date
    if payload.title is not None:
        task.title = payload.title.strip()
    if payload.description is not None:
        task.description = payload.description.strip() or None
    if payload.estimated_minutes is not None:
        task.estimated_minutes = payload.estimated_minutes

    prev_status = task.status
    if payload.status is not None and payload.status.value != prev_status:
        task.status = payload.status.value
        if payload.status == TaskStatus.COMPLETED:
            task.completed_at = datetime.now(UTC)
            record_event(
                db,
                user_id=current_user.id,
                course_id=plan.course_id,
                topic_id=task.topic_id,
                event_type=EventType.STUDY_TASK_COMPLETED,
                entity_type="study_task",
                entity_id=task.id,
            )
        elif payload.status == TaskStatus.SKIPPED:
            record_event(
                db,
                user_id=current_user.id,
                course_id=plan.course_id,
                topic_id=task.topic_id,
                event_type=EventType.STUDY_TASK_SKIPPED,
                entity_type="study_task",
                entity_id=task.id,
            )
        else:
            task.completed_at = None

    db.commit()
    db.refresh(task)
    return StudyTaskOut.model_validate(task)


def delete_task(db: Session, current_user: User, task_id: uuid.UUID) -> None:
    """Delete a study task (PLN-9)."""
    task = _require_owned_task(db, current_user, task_id)
    db.delete(task)
    db.commit()
