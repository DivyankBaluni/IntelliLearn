"""Quizzes and attempts Pydantic schemas (QZ-1..8)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import AttemptStatus, QuestionDifficulty, QuizDifficulty, QuizStatus


class QuizCreate(BaseModel):
    topic_id: uuid.UUID | None = None
    material_ids: list[uuid.UUID] | None = None
    num_questions: int = Field(default=5, ge=1, le=20)
    difficulty: QuizDifficulty = QuizDifficulty.MIXED
    title: str | None = Field(default=None, min_length=1, max_length=200)
    allow_general_knowledge: bool = False


class QuizOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    topic_id: uuid.UUID | None
    title: str
    difficulty: QuizDifficulty
    requested_count: int
    status: QuizStatus
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class QuizQuestionPublicOut(BaseModel):
    """Question returned before submission: NO correct_index or explanation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    position: int
    question_text: str
    options: list[str]
    difficulty: QuestionDifficulty
    topic_id: uuid.UUID


class QuizDetailOut(QuizOut):
    questions: list[QuizQuestionPublicOut] = Field(default_factory=list)


class AttemptStartOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    quiz_id: uuid.UUID
    status: AttemptStatus
    started_at: datetime
    max_score: int


class AttemptSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    quiz_id: uuid.UUID
    status: AttemptStatus
    started_at: datetime
    submitted_at: datetime | None = None
    score: int | None = None
    max_score: int
    duration_seconds: int | None = None


class AttemptAnswerIn(BaseModel):
    question_id: uuid.UUID
    selected_index: int | None = Field(default=None, ge=0, le=3)
    time_taken_seconds: int | None = Field(default=None, ge=0, le=3600)


class AttemptSubmitIn(BaseModel):
    answers: list[AttemptAnswerIn] = Field(default_factory=list)


class GradedQuestionResultOut(BaseModel):
    question_id: uuid.UUID
    question_text: str
    options: list[str]
    selected_index: int | None
    correct_index: int
    is_correct: bool
    explanation: str
    topic_id: uuid.UUID
    source_chunk_ids: list[uuid.UUID]


class TopicBreakdownOut(BaseModel):
    topic_id: uuid.UUID
    topic_title: str
    correct: int
    total: int


class MasteryUpdateOut(BaseModel):
    topic_id: uuid.UUID
    before: float
    after: float
    confidence: float
    estimator: str


class AttemptResultOut(BaseModel):
    attempt_id: uuid.UUID
    quiz_id: uuid.UUID
    status: AttemptStatus
    score: int
    max_score: int
    percentage: float
    duration_seconds: int
    results: list[GradedQuestionResultOut]
    topic_breakdown: list[TopicBreakdownOut]
    mastery_update: list[MasteryUpdateOut]
