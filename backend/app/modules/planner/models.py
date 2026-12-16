"""Study_plans and study_tasks ORM models (docs/03_DATABASE.md §5.17–5.18)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    Time,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.enums import (
    AvailabilityExceptionKind,
    GlobalSessionType,
    PlanMethod,
    PlanStatus,
    TaskOrigin,
    TaskStatus,
    TaskType,
    enum_values,
)


class StudyPlan(Base):
    __tablename__ = "study_plans"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'active'"))
    generation_method: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'rule_based'")
    )
    params: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    last_adjusted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_study_plans_date_order"),
        CheckConstraint("(end_date - start_date) <= 120", name="ck_study_plans_window_max"),
        CheckConstraint(f"status IN {enum_values(PlanStatus)}", name="ck_study_plans_status"),
        CheckConstraint(
            f"generation_method IN {enum_values(PlanMethod)}", name="ck_study_plans_method"
        ),
        Index(
            "ux_plan_one_active",
            user_id,
            course_id,
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    tasks: Mapped[list[StudyTask]] = relationship(
        "StudyTask", back_populates="plan", cascade="all, delete-orphan"
    )


class StudyTask(Base):
    __tablename__ = "study_tasks"
    __table_args__ = (
        CheckConstraint(f"task_type IN {enum_values(TaskType)}", name="ck_study_tasks_type"),
        CheckConstraint("estimated_minutes BETWEEN 5 AND 240", name="ck_study_tasks_est_minutes"),
        CheckConstraint(f"status IN {enum_values(TaskStatus)}", name="ck_study_tasks_status"),
        CheckConstraint(f"origin IN {enum_values(TaskOrigin)}", name="ck_study_tasks_origin"),
        Index("ix_tasks_plan_due", "plan_id", "due_date"),
        Index("ix_tasks_user_status_due", "user_id", "status", "due_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("study_plans.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    topic_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("topics.id", ondelete="CASCADE"),
        nullable=False,
    )
    material_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("materials.id", ondelete="SET NULL"),
        nullable=True,
    )
    recommendation_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("recommendations.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    task_type: Mapped[str] = mapped_column(Text, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pending'"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    origin: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'generated'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    plan: Mapped[StudyPlan] = relationship("StudyPlan", back_populates="tasks")


class UserPlannerPreference(Base):
    __tablename__ = "user_planner_preferences"
    __table_args__ = (
        CheckConstraint("preferred_session_minutes BETWEEN 15 AND 180", name="ck_pref_session_min"),
        CheckConstraint("min_session_minutes BETWEEN 5 AND 120", name="ck_pref_min_session"),
        CheckConstraint("max_session_minutes BETWEEN 15 AND 240", name="ck_pref_max_session"),
        CheckConstraint("break_minutes BETWEEN 0 AND 60", name="ck_pref_break_min"),
        CheckConstraint("daily_max_minutes BETWEEN 15 AND 720", name="ck_pref_daily_max"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    preferred_session_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("45")
    )
    min_session_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("20")
    )
    max_session_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("90")
    )
    break_minutes: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("10"))
    daily_max_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("180")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class UserAvailabilityRule(Base):
    __tablename__ = "user_availability_rules"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_avail_rule_weekday"),
        CheckConstraint("end_time > start_time", name="ck_avail_rule_time_order"),
        Index("ix_avail_rules_user_day", "user_id", "weekday"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    weekday: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class UserAvailabilityException(Base):
    __tablename__ = "user_availability_exceptions"
    __table_args__ = (
        CheckConstraint(
            f"kind IN {enum_values(AvailabilityExceptionKind)}",
            name="ck_avail_exc_kind",
        ),
        Index("ix_avail_exc_user_date", "user_id", "exception_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    exception_date: Mapped[date] = mapped_column(Date, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    start_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    end_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class GlobalStudySession(Base):
    __tablename__ = "global_study_sessions"
    __table_args__ = (
        CheckConstraint("end_time > start_time", name="ck_global_session_time_order"),
        CheckConstraint("duration_minutes BETWEEN 5 AND 240", name="ck_global_session_dur"),
        CheckConstraint(
            f"session_type IN {enum_values(GlobalSessionType)}",
            name="ck_global_session_type",
        ),
        CheckConstraint(
            f"status IN {enum_values(TaskStatus)}",
            name="ck_global_session_status",
        ),
        CheckConstraint(
            f"origin IN {enum_values(TaskOrigin)}",
            name="ck_global_session_origin",
        ),
        Index("ix_global_sessions_user_date", "user_id", "session_date", "start_time"),
        Index("ix_global_sessions_course", "course_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=False,
    )
    topic_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("topics.id", ondelete="CASCADE"),
        nullable=False,
    )
    session_date: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    session_type: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pending'"))
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    purpose: Mapped[str | None] = mapped_column(Text, nullable=True)
    origin: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'generated'"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
