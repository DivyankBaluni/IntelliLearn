"""Topic Pydantic schemas (TOP-1..6)."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import TopicClassificationStatus, TopicComplexity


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
    complexity: TopicComplexity = TopicComplexity.MEDIUM
    estimated_minutes: int = Field(default=45, ge=5, le=600)
    key_concepts: list[str] = Field(default_factory=list, max_length=20)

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
    complexity: TopicComplexity | None = None
    estimated_minutes: int | None = Field(default=None, ge=5, le=600)
    classification_status: TopicClassificationStatus | None = None
    key_concepts: list[str] | None = Field(default=None, max_length=20)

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


class TopicMergeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_topic_id: uuid.UUID


class TopicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    parent_topic_id: uuid.UUID | None
    title: str
    description: str | None
    position: int
    is_default: bool
    complexity: str = "medium"
    importance_score: float = 0.5
    estimated_minutes: int = 45
    classification_confidence: float = 1.0
    classification_status: str = "manual"
    key_concepts: list[str] = Field(default_factory=list)
    source_pages: list[dict[str, object]] = Field(default_factory=list)
    material_exam_evidence: dict[str, object] = Field(default_factory=dict)
    external_exam_evidence: dict[str, object] = Field(default_factory=dict)
    prerequisite_topic_ids: list[uuid.UUID] = Field(default_factory=list)
    has_ready_content: bool = False
    children: list[TopicOut] | None = None


class TopicListOut(BaseModel):
    items: list[TopicOut]


class ExamEvidenceRefreshOut(BaseModel):
    updated_topics: int
    available_count: int
    unavailable_count: int
