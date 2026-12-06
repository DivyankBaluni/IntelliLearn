"""Course Pydantic schemas (CRS-1..6)."""

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import CourseStatus


def _strip_optional(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class CourseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=50)
    description: str | None = Field(default=None, max_length=4000)
    target_date: date | None = None

    @field_validator("title")
    @classmethod
    def _strip_title(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Title cannot be blank.")
        return s

    @field_validator("code", "description")
    @classmethod
    def _strip_opt(cls, v: str | None) -> str | None:
        return _strip_optional(v)


class CourseUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=50)
    description: str | None = Field(default=None, max_length=4000)
    target_date: date | None = None
    status: CourseStatus | None = None

    @field_validator("title")
    @classmethod
    def _strip_title(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        if not s:
            raise ValueError("Title cannot be blank.")
        return s

    @field_validator("code", "description")
    @classmethod
    def _strip_opt(cls, v: str | None) -> str | None:
        return _strip_optional(v)


class CourseCountsOut(BaseModel):
    topics: int
    materials: int
    ready_materials: int


class CourseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    code: str | None
    description: str | None
    target_date: date | None
    status: str
    counts: CourseCountsOut
    created_at: datetime
    updated_at: datetime


class CourseProgressOut(BaseModel):
    topics_total: int
    topics_mastered: int
    topics_unassessed: int
    materials_ready: int
    materials_total: int
    tasks_completed: int
    tasks_total: int
    overall_percent: float
