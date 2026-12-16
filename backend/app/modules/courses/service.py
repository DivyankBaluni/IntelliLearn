"""Courses service: ownership checks, CRUD, progress, and storage cleanup."""

import shutil
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import (
    CourseStatus,
    EnrollmentRole,
    EnrollmentStatus,
    MaterialStatus,
    TaskStatus,
)
from app.core.errors import ConflictError, NotFoundError
from app.core.pagination import PageOut
from app.modules.analytics.models import TopicMastery
from app.modules.courses.models import Course, Enrollment
from app.modules.courses.schemas import (
    CourseCountsOut,
    CourseCreate,
    CourseOut,
    CourseProgressOut,
    CourseUpdate,
)
from app.modules.materials.models import Material
from app.modules.planner.models import StudyPlan, StudyTask
from app.modules.topics.models import Topic
from app.modules.users.models import User
from app.rag.runtime import get_vector_store


def get_owned_course(db: Session, user: User, course_id: uuid.UUID) -> Course:
    """Return owned course with active enrollment; raise NotFoundError (404) otherwise."""
    stmt = (
        select(Course)
        .join(Enrollment, Enrollment.course_id == Course.id)
        .where(
            Course.id == course_id,
            Course.owner_id == user.id,
            Enrollment.user_id == user.id,
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
        )
    )
    course = db.execute(stmt).scalar_one_or_none()
    if course is None:
        raise NotFoundError("Course not found.")
    return course


def _course_counts(db: Session, course_id: uuid.UUID) -> CourseCountsOut:
    topics_cnt = (
        db.execute(
            select(func.count()).select_from(Topic).where(Topic.course_id == course_id)
        ).scalar_one()
        or 0
    )
    materials_cnt = (
        db.execute(
            select(func.count()).select_from(Material).where(Material.course_id == course_id)
        ).scalar_one()
        or 0
    )
    ready_cnt = (
        db.execute(
            select(func.count())
            .select_from(Material)
            .where(
                Material.course_id == course_id,
                Material.status == MaterialStatus.READY.value,
            )
        ).scalar_one()
        or 0
    )
    return CourseCountsOut(
        topics=int(topics_cnt),
        materials=int(materials_cnt),
        ready_materials=int(ready_cnt),
    )


def _to_course_out(db: Session, course: Course) -> CourseOut:
    return CourseOut(
        id=course.id,
        title=course.title,
        code=course.code,
        description=course.description,
        target_date=course.target_date,
        status=course.status,
        counts=_course_counts(db, course.id),
        created_at=course.created_at,
        updated_at=course.updated_at,
    )


def create_course(db: Session, user: User, payload: CourseCreate) -> CourseOut:
    """Create a course with an owner enrollment and default 'General' topic."""
    course = Course(
        owner_id=user.id,
        title=payload.title,
        code=payload.code,
        description=payload.description,
        target_date=payload.target_date,
        status=CourseStatus.ACTIVE.value,
    )
    db.add(course)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "A course with this title already exists.",
            code="duplicate_course",
        ) from exc

    db.add(
        Enrollment(
            user_id=user.id,
            course_id=course.id,
            role=EnrollmentRole.OWNER.value,
            status=EnrollmentStatus.ACTIVE.value,
        )
    )
    db.add(
        Topic(
            course_id=course.id,
            title="General",
            position=0,
            is_default=True,
        )
    )
    db.commit()
    db.refresh(course)
    return _to_course_out(db, course)


def list_courses(
    db: Session,
    user: User,
    *,
    status_filter: CourseStatus | None = None,
    limit: int = 20,
    offset: int = 0,
) -> PageOut[CourseOut]:
    """List courses where the user has an active enrollment."""
    base_where = [
        Course.owner_id == user.id,
        Enrollment.user_id == user.id,
        Enrollment.status == EnrollmentStatus.ACTIVE.value,
    ]
    if status_filter is not None:
        base_where.append(Course.status == status_filter.value)

    total = (
        db.execute(
            select(func.count())
            .select_from(Course)
            .join(Enrollment, Enrollment.course_id == Course.id)
            .where(*base_where)
        ).scalar_one()
        or 0
    )
    rows = (
        db.execute(
            select(Course)
            .join(Enrollment, Enrollment.course_id == Course.id)
            .where(*base_where)
            .order_by(Course.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return PageOut[CourseOut](
        items=[_to_course_out(db, c) for c in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


def get_course(db: Session, user: User, course_id: uuid.UUID) -> CourseOut:
    """Return a single owned course."""
    course = get_owned_course(db, user, course_id)
    return _to_course_out(db, course)


def update_course(
    db: Session,
    user: User,
    course_id: uuid.UUID,
    payload: CourseUpdate,
) -> CourseOut:
    """Partially update an owned course."""
    course = get_owned_course(db, user, course_id)
    if "title" in payload.model_fields_set and payload.title is not None:
        course.title = payload.title
    if "code" in payload.model_fields_set:
        course.code = payload.code
    if "description" in payload.model_fields_set:
        course.description = payload.description
    if "target_date" in payload.model_fields_set:
        course.target_date = payload.target_date
    if "status" in payload.model_fields_set and payload.status is not None:
        course.status = payload.status.value

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "A course with this title already exists.",
            code="duplicate_course",
        ) from exc

    db.refresh(course)
    return _to_course_out(db, course)


def delete_course(
    db: Session,
    user: User,
    course_id: uuid.UUID,
    settings: Settings,
) -> None:
    """Delete an owned course, all dependent DB rows, uploaded files, and FAISS index."""
    course = get_owned_course(db, user, course_id)
    db.delete(course)
    db.commit()

    base = settings.resolved_data_dir
    uploads_dir = base / "uploads" / str(user.id) / str(course_id)
    if uploads_dir.exists():
        shutil.rmtree(uploads_dir, ignore_errors=True)

    get_vector_store(settings).delete_course((user.id, course_id))


def get_course_progress(
    db: Session,
    user: User,
    course_id: uuid.UUID,
    settings: Settings,
) -> CourseProgressOut:
    """Compute course mastery coverage and resource counts per docs/06_ML_ENGINE.md §9.3."""
    get_owned_course(db, user, course_id)

    topics_total = int(
        db.execute(
            select(func.count()).select_from(Topic).where(Topic.course_id == course_id)
        ).scalar_one()
        or 0
    )
    materials_total = int(
        db.execute(
            select(func.count()).select_from(Material).where(Material.course_id == course_id)
        ).scalar_one()
        or 0
    )
    materials_ready = int(
        db.execute(
            select(func.count())
            .select_from(Material)
            .where(
                Material.course_id == course_id,
                Material.status == MaterialStatus.READY.value,
            )
        ).scalar_one()
        or 0
    )
    tasks_total = int(
        db.execute(
            select(func.count())
            .select_from(StudyTask)
            .join(StudyPlan, StudyPlan.id == StudyTask.plan_id)
            .where(
                StudyTask.user_id == user.id,
                StudyPlan.course_id == course_id,
            )
        ).scalar_one()
        or 0
    )
    tasks_completed = int(
        db.execute(
            select(func.count())
            .select_from(StudyTask)
            .join(StudyPlan, StudyPlan.id == StudyTask.plan_id)
            .where(
                StudyTask.user_id == user.id,
                StudyPlan.course_id == course_id,
                StudyTask.status == TaskStatus.COMPLETED.value,
            )
        ).scalar_one()
        or 0
    )

    eligible_topic_ids = (
        db.execute(
            select(Material.topic_id)
            .where(
                Material.course_id == course_id,
                Material.status == MaterialStatus.READY.value,
            )
            .distinct()
        )
        .scalars()
        .all()
    )

    if not eligible_topic_ids:
        return CourseProgressOut(
            topics_total=topics_total,
            topics_mastered=0,
            topics_unassessed=0,
            materials_ready=materials_ready,
            materials_total=materials_total,
            tasks_completed=tasks_completed,
            tasks_total=tasks_total,
            overall_percent=0.0,
        )

    mastery_rows = (
        db.execute(
            select(TopicMastery).where(
                TopicMastery.user_id == user.id,
                TopicMastery.course_id == course_id,
                TopicMastery.topic_id.in_(eligible_topic_ids),
            )
        )
        .scalars()
        .all()
    )
    mastery_by_topic = {row.topic_id: row for row in mastery_rows}

    topics_mastered = 0
    topics_unassessed = 0
    for tid in eligible_topic_ids:
        row = mastery_by_topic.get(tid)
        if row is None or row.attempts_count == 0:
            topics_unassessed += 1
        elif (
            float(row.mastery_score) >= settings.mastery_weak_threshold
            and row.attempts_count >= settings.mastery_min_attempts_confident
        ):
            topics_mastered += 1

    overall_percent = round(100.0 * topics_mastered / len(eligible_topic_ids), 2)
    return CourseProgressOut(
        topics_total=topics_total,
        topics_mastered=topics_mastered,
        topics_unassessed=topics_unassessed,
        materials_ready=materials_ready,
        materials_total=materials_total,
        tasks_completed=tasks_completed,
        tasks_total=tasks_total,
        overall_percent=overall_percent,
    )
