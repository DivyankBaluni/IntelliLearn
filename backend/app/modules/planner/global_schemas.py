"""Pydantic schemas for hybrid availability and global cross-subject timetable (Stage 4)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.enums import AvailabilityExceptionKind, GlobalSessionType, TaskOrigin, TaskStatus


class PlannerPreferencesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferred_session_minutes: int = Field(default=45, ge=15, le=180)
    min_session_minutes: int = Field(default=20, ge=5, le=120)
    max_session_minutes: int = Field(default=90, ge=15, le=240)
    break_minutes: int = Field(default=10, ge=0, le=60)
    daily_max_minutes: int = Field(default=180, ge=15, le=720)

    @model_validator(mode="after")
    def _check_bounds(self) -> PlannerPreferencesIn:
        if self.min_session_minutes > self.preferred_session_minutes:
            raise ValueError("min_session_minutes cannot exceed preferred_session_minutes.")
        if self.preferred_session_minutes > self.max_session_minutes:
            raise ValueError("preferred_session_minutes cannot exceed max_session_minutes.")
        return self


class PlannerPreferencesOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    preferred_session_minutes: int
    min_session_minutes: int
    max_session_minutes: int
    break_minutes: int
    daily_max_minutes: int


class WeeklyRuleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def _check_order(self) -> WeeklyRuleIn:
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time.")
        return self


class WeeklyRulesReplaceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rules: list[WeeklyRuleIn] = Field(max_length=35)


class WeeklyRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    weekday: int
    start_time: time
    end_time: time


class AvailabilityExceptionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exception_date: date
    kind: AvailabilityExceptionKind
    start_time: time | None = None
    end_time: time | None = None
    reason: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _check_times(self) -> AvailabilityExceptionIn:
        if self.kind == AvailabilityExceptionKind.UNAVAILABLE_DAY:
            return self
        if self.start_time is None or self.end_time is None:
            raise ValueError("start_time and end_time are required for free_block/busy_block.")
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time.")
        return self


class AvailabilityExceptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    exception_date: date
    kind: AvailabilityExceptionKind
    start_time: time | None
    end_time: time | None
    reason: str | None


class AvailabilityOverviewOut(BaseModel):
    preferences: PlannerPreferencesOut
    weekly_rules: list[WeeklyRuleOut]
    exceptions: list[AvailabilityExceptionOut]
    has_configured_availability: bool


class GlobalScheduleGenerateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date
    end_date: date
    course_ids: list[uuid.UUID] | None = Field(default=None, max_length=20)
    replace_future_generated: bool = True

    @model_validator(mode="after")
    def _check_dates(self) -> GlobalScheduleGenerateIn:
        if self.end_date < self.start_date:
            raise ValueError("end_date must be >= start_date.")
        if (self.end_date - self.start_date).days > 120:
            raise ValueError("Planning window cannot exceed 120 days.")
        return self


class GlobalAdjustIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    end_date: date
    start_date: date | None = None
    course_ids: list[uuid.UUID] | None = Field(default=None, max_length=20)
    preview: bool = True


class GlobalSessionCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_id: uuid.UUID
    topic_id: uuid.UUID
    session_date: date
    start_time: time
    end_time: time
    session_type: GlobalSessionType = GlobalSessionType.LEARNING
    title: str = Field(min_length=1, max_length=255)
    purpose: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _check_times(self) -> GlobalSessionCreateIn:
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time.")
        return self


class GlobalSessionUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TaskStatus | None = None
    session_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    session_type: GlobalSessionType | None = None
    topic_id: uuid.UUID | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    purpose: str | None = Field(default=None, max_length=1000)


class GlobalSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    course_title: str
    topic_id: uuid.UUID
    topic_title: str
    session_date: date
    start_time: time
    end_time: time
    duration_minutes: int
    session_type: GlobalSessionType
    status: TaskStatus
    title: str
    purpose: str | None
    origin: TaskOrigin
    completed_at: datetime | None


class UnscheduledTopicOut(BaseModel):
    course_id: uuid.UUID
    course_title: str
    topic_id: uuid.UUID
    topic_title: str
    remaining_minutes: int
    reason: str


class GlobalSessionListOut(BaseModel):
    items: list[GlobalSessionOut]


class GlobalScheduleGenerateOut(BaseModel):
    sessions: list[GlobalSessionOut]
    unscheduled: list[UnscheduledTopicOut]
    explanation: str


class GlobalAdjustOut(BaseModel):
    preview: bool
    preserved_completed_count: int
    removed_future_count: int
    added_sessions_count: int
    sessions: list[GlobalSessionOut]
    unscheduled: list[UnscheduledTopicOut]
    explanation: str
