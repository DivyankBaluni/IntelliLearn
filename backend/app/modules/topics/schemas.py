"""Topic Pydantic schemas (TOP-1..6)."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _strip_optional(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class TopicCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    parent_topic_id: uuid.UUID | None = None
    position: int = Field(default=0, ge=0, le=10000)

    @field_validator("title")
    @classmethod
    def _strip_title(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Title cannot be blank.")
        return s

    @field_validator("description")
    @classmethod
    def _strip_desc(cls, v: str | None) -> str | None:
        return _strip_optional(v)


class TopicUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    parent_topic_id: uuid.UUID | None = None
    position: int | None = Field(default=None, ge=0, le=10000)

    @field_validator("title")
    @classmethod
    def _strip_title(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        if not s:
            raise ValueError("Title cannot be blank.")
        return s

    @field_validator("description")
    @classmethod
    def _strip_desc(cls, v: str | None) -> str | None:
        return _strip_optional(v)


class TopicPrerequisitesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prerequisite_topic_ids: list[uuid.UUID] = Field(max_length=10)


class TopicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    parent_topic_id: uuid.UUID | None
    title: str
    description: str | None
    position: int
    is_default: bool
    prerequisite_topic_ids: list[uuid.UUID] = Field(default_factory=list)
    children: list[TopicOut] | None = None


class TopicListOut(BaseModel):
    items: list[TopicOut]
