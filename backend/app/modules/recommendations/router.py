"""Recommendations router (REC-1..3)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.enums import RecStatus
from app.core.security import get_current_user
from app.modules.recommendations import service
from app.modules.recommendations.schemas import (
    RecommendationListOut,
    RecommendationOut,
    RecommendationRefreshOut,
    RecommendationStatusUpdate,
)
from app.modules.users.models import User

router = APIRouter(prefix="/api/v1", tags=["recommendations"])


@router.get("/courses/{course_id}/recommendations", response_model=RecommendationListOut)
def list_recommendations(
    course_id: uuid.UUID,
    status_filter: RecStatus = Query(default=RecStatus.ACTIVE, alias="status"),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> RecommendationListOut:
    """List latest recommendations for a course (REC-1)."""
    return service.list_recommendations(
        db,
        current_user,
        course_id,
        status_filter=status_filter,
    )


@router.post(
    "/courses/{course_id}/recommendations/refresh",
    response_model=RecommendationRefreshOut,
    status_code=status.HTTP_201_CREATED,
)
def refresh_recommendations(
    course_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> RecommendationRefreshOut:
    """Recompute recommendations from current mastery (REC-2)."""
    return service.refresh_recommendations(db, current_user, course_id, settings)


@router.patch("/recommendations/{recommendation_id}", response_model=RecommendationOut)
def update_recommendation(
    recommendation_id: uuid.UUID,
    payload: RecommendationStatusUpdate,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> RecommendationOut:
    """Dismiss or complete an active recommendation (REC-3)."""
    return service.update_recommendation_status(db, current_user, recommendation_id, payload)
