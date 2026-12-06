"""Recommendations Pydantic schemas (REC-1..3)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.core.enums import RecStatus, RecType


class RecommendationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    topic_id: uuid.UUID
    topic_title: str
    material_id: uuid.UUID | None = None
    material_title: str | None = None
    rec_type: RecType
    rank: int
    priority_score: float
    reason_codes: list[str]
    explanation: str
    status: RecStatus
    generated_at: datetime
    score_components: dict[str, float]


class RecommendationListOut(BaseModel):
    items: list[RecommendationOut]


class RecommendationRefreshOut(BaseModel):
    batch_id: uuid.UUID
    items: list[RecommendationOut]


class RecommendationStatusUpdate(BaseModel):
    status: Literal["dismissed", "completed"]
