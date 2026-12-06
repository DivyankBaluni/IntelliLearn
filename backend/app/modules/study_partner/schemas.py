"""Study Partner Pydantic schemas (docs/04_API_SPECIFICATION.md §5.5)."""

from __future__ import annotations

import re
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.enums import MessageMode
from app.core.pagination import PageOut

_CONTROL_CHARS_KEEP_NL_TAB_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _clean_text(value: str) -> str:
    return _CONTROL_CHARS_KEEP_NL_TAB_RE.sub("", value).strip()


class ConversationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    topic_id: uuid.UUID | None = None

    @field_validator("title")
    @classmethod
    def _clean_title(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = _clean_text(v)
        if not cleaned:
            raise ValueError("Title cannot be blank.")
        return cleaned


class ConversationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, v: str) -> str:
        cleaned = _clean_text(v)
        if not cleaned:
            raise ValueError("Title cannot be blank.")
        return cleaned


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    topic_id: uuid.UUID | None
    title: str | None
    created_at: datetime
    updated_at: datetime


class MessageSourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    label: str
    material_title: str
    page_start: int
    page_end: int
    snippet: str
    score: float
    cited: bool
    chunk_id: uuid.UUID | None
    material_id: uuid.UUID | None


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    mode: str
    grounded: bool | None
    status: str
    created_at: datetime
    sources: list[MessageSourceOut] = Field(default_factory=list)


class ConversationDetailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    topic_id: uuid.UUID | None
    title: str | None
    created_at: datetime
    updated_at: datetime
    messages: PageOut[MessageOut]


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=4000)
    mode: MessageMode = MessageMode.QA
    topic_id: uuid.UUID | None = None
    material_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    allow_general_knowledge: bool = False

    @field_validator("content")
    @classmethod
    def _sanitize_content(cls, v: str) -> str:
        cleaned = _clean_text(v)
        if not cleaned:
            raise ValueError("Message content cannot be blank.")
        if len(cleaned) > 4000:
            raise ValueError("Message content must be at most 4000 characters.")
        return cleaned

    @model_validator(mode="after")
    def _validate_summarize_scope(self) -> AskRequest:
        if (
            self.mode == MessageMode.SUMMARIZE
            and self.topic_id is None
            and len(self.material_ids) != 1
        ):
            raise ValueError("Summarize mode requires topic_id or exactly one material_id.")
        return self


class AskResponseOut(BaseModel):
    user_message: MessageOut
    assistant_message: MessageOut
