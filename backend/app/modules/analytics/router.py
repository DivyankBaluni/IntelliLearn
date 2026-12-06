"""Analytics router (AN-1..5)."""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import get_current_user
from app.modules.analytics import service
from app.modules.analytics.schemas import (
    AnalyticsActivityOut,
    AnalyticsHistoryOut,
    AnalyticsOverviewOut,
    RecomputeOut,
    TopicAnalyticsOut,
)
from app.modules.users.models import User

router = APIRouter(prefix="/api/v1", tags=["analytics"])


@router.get("/courses/{course_id}/analytics/overview", response_model=AnalyticsOverviewOut)
def get_analytics_overview(
    course_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> AnalyticsOverviewOut:
    """Return course analytics overview (AN-1)."""
    return service.get_overview(db, current_user, course_id, settings)


@router.get("/courses/{course_id}/analytics/topics", response_model=list[TopicAnalyticsOut])
def get_analytics_topics(
    course_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> list[TopicAnalyticsOut]:
    """Return per-topic mastery and status (AN-2)."""
    return service.get_topics_analytics(db, current_user, course_id, settings)


@router.get("/courses/{course_id}/analytics/history", response_model=AnalyticsHistoryOut)
def get_analytics_history(
    course_id: uuid.UUID,
    topic_id: uuid.UUID | None = Query(default=None),  # noqa: B008
    date_from: date | None = Query(default=None, alias="from"),  # noqa: B008
    date_to: date | None = Query(default=None, alias="to"),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> AnalyticsHistoryOut:
    """Return accuracy and mastery progression over time (AN-3)."""
    return service.get_history(
        db,
        current_user,
        course_id,
        settings,
        topic_id=topic_id,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/courses/{course_id}/analytics/activity", response_model=AnalyticsActivityOut)
def get_analytics_activity(
    course_id: uuid.UUID,
    date_from: date | None = Query(default=None, alias="from"),  # noqa: B008
    date_to: date | None = Query(default=None, alias="to"),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> AnalyticsActivityOut:
    """Return daily counts of learning events (AN-4)."""
    return service.get_activity(
        db,
        current_user,
        course_id,
        date_from=date_from,
        date_to=date_to,
    )


@router.post("/courses/{course_id}/analytics/recompute", response_model=RecomputeOut)
def recompute_analytics(
    course_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> RecomputeOut:
    """Recompute mastery for all topics in the course (AN-5)."""
    return service.recompute_course_mastery(db, current_user, course_id, settings)
