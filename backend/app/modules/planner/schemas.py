"""Study plans and tasks Pydantic schemas (PLN-1..9)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import PlanMethod, PlanStatus, TaskOrigin, TaskStatus, TaskType


class StudyPlanCreate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    start_date: date
    end_date: date
    daily_minutes: int = Field(default=60, ge=15, le=480)
    study_weekdays: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4])
    topic_ids: list[uuid.UUID] | None = None
    topic_priorities: dict[uuid.UUID, int] | None = None
    topic_difficulties: dict[uuid.UUID, Literal["easy", "medium", "hard"]] | None = None
    exam_date: date | None = None
    use_llm_wording: bool = False
    today: date | None = None


class StudyPlanUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    status: Literal["archived", "completed"] | None = None


class StudyPlanAdjustIn(BaseModel):
    today: date


class StudyTaskCreate(BaseModel):
    topic_id: uuid.UUID
    title: str = Field(min_length=1, max_length=255)
    task_type: TaskType = TaskType.REVIEW
    due_date: date
    estimated_minutes: int = Field(default=30, ge=5, le=240)
    description: str | None = Field(default=None, max_length=2000)
    material_id: uuid.UUID | None = None


class StudyTaskUpdate(BaseModel):
    status: TaskStatus | None = None
    due_date: date | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    estimated_minutes: int | None = Field(default=None, ge=5, le=240)


class StudyTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    plan_id: uuid.UUID
    topic_id: uuid.UUID
    material_id: uuid.UUID | None = None
    recommendation_id: uuid.UUID | None = None
    title: str
    description: str | None = None
    task_type: TaskType
    due_date: date
    estimated_minutes: int
    status: TaskStatus
    completed_at: datetime | None = None
    position: int
    origin: TaskOrigin


class PlanProgressOut(BaseModel):
    completed: int
    total: int


class StudyPlanSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    title: str
    start_date: date
    end_date: date
    status: PlanStatus
    generation_method: PlanMethod
    last_adjusted_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class StudyPlanDetailOut(StudyPlanSummaryOut):
    params: dict[str, object]
    tasks: list[StudyTaskOut]
    progress: PlanProgressOut
