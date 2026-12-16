"""Material Pydantic schemas (MAT-1..5, 7)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MaterialUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=255)
    topic_id: uuid.UUID | None = None

    @field_validator("title")
    @classmethod
    def _strip_title(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        if not s:
            raise ValueError("Title cannot be blank.")
        return s


class MaterialOut(BaseModel):
    """Public material representation (never exposes storage_path)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    topic_id: uuid.UUID
    title: str
    original_filename: str
    file_size_bytes: int
    page_count: int | None
    word_count: int | None
    status: str
    processing_stage: str | None
    error_code: str | None
    error_message: str | None
    chunk_count: int
    embedding_model: str | None
    classification_summary: dict[str, object] = Field(default_factory=dict)
    created_at: datetime
    processed_at: datetime | None


class DocumentChunkOut(BaseModel):
    """Public chunk inspection schema (MAT-8)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    chunk_index: int
    page_start: int
    page_end: int
    word_count: int
    content: str
