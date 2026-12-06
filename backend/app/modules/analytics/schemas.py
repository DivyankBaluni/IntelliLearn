"""Analytics Pydantic schemas (AN-1..5)."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel


class WeakTopicOut(BaseModel):
    topic_id: uuid.UUID
    title: str
    mastery: float


class AnalyticsOverviewOut(BaseModel):
    attempts_total: int
    questions_answered: int
    overall_accuracy: float | None
    last_activity_at: datetime | None
    weak_topics: list[WeakTopicOut]
    streak_days: int


class TopicAnalyticsOut(BaseModel):
    topic_id: uuid.UUID
    title: str
    mastery_score: float
    confidence: float
    attempts_count: int
    correct_count: int
    last_attempt_at: datetime | None
    status: str
    estimator: str
    model_version: str | None = None


class HistoryPointOut(BaseModel):
    attempt_id: uuid.UUID
    submitted_at: datetime
    topic_id: uuid.UUID
    accuracy: float
    mastery_after: float


class AnalyticsHistoryOut(BaseModel):
    points: list[HistoryPointOut]


class DailyActivityOut(BaseModel):
    day: date
    total: int
    by_type: dict[str, int]


class AnalyticsActivityOut(BaseModel):
    days: list[DailyActivityOut]


class RecomputeOut(BaseModel):
    recomputed: int
