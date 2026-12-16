"""API router for hybrid availability and global cross-subject timetable (Stage 4)."""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import get_current_user
from app.modules.planner import global_service
from app.modules.planner.global_schemas import (
    AvailabilityExceptionIn,
    AvailabilityExceptionOut,
    AvailabilityOverviewOut,
    GlobalAdjustIn,
    GlobalAdjustOut,
    GlobalScheduleGenerateIn,
    GlobalScheduleGenerateOut,
    GlobalSessionCreateIn,
    GlobalSessionListOut,
    GlobalSessionOut,
    GlobalSessionUpdateIn,
    PlannerPreferencesIn,
    PlannerPreferencesOut,
    WeeklyRuleOut,
    WeeklyRulesReplaceIn,
)
from app.modules.users.models import User

router = APIRouter(prefix="/api/v1", tags=["global-planner"])


@router.get("/availability", response_model=AvailabilityOverviewOut)
def get_availability(
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> AvailabilityOverviewOut:
    return global_service.get_availability_overview(db, current_user)


@router.put("/availability/preferences", response_model=PlannerPreferencesOut)
def put_preferences(
    payload: PlannerPreferencesIn,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> PlannerPreferencesOut:
    return global_service.update_preferences(db, current_user, payload)


@router.put("/availability/weekly", response_model=list[WeeklyRuleOut])
def put_weekly_rules(
    payload: WeeklyRulesReplaceIn,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> list[WeeklyRuleOut]:
    return global_service.replace_weekly_rules(db, current_user, payload)


@router.post(
    "/availability/exceptions",
    response_model=AvailabilityExceptionOut,
    status_code=status.HTTP_201_CREATED,
)
def post_exception(
    payload: AvailabilityExceptionIn,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> AvailabilityExceptionOut:
    return global_service.add_availability_exception(db, current_user, payload)


@router.delete("/availability/exceptions/{exception_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_exception(
    exception_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> Response:
    global_service.delete_availability_exception(db, current_user, exception_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/global-planner/sessions", response_model=GlobalSessionListOut)
def list_sessions(
    start_date: date | None = Query(default=None),  # noqa: B008
    end_date: date | None = Query(default=None),  # noqa: B008
    course_id: uuid.UUID | None = Query(default=None),  # noqa: B008
    status_filter: str | None = Query(default=None, alias="status"),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> GlobalSessionListOut:
    return global_service.list_global_sessions(
        db,
        current_user,
        start_date=start_date,
        end_date=end_date,
        course_id=course_id,
        status_filter=status_filter,
    )


@router.post("/global-planner/generate", response_model=GlobalScheduleGenerateOut)
def generate_timetable(
    payload: GlobalScheduleGenerateIn,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> GlobalScheduleGenerateOut:
    return global_service.generate_global_timetable(db, current_user, payload)


@router.post("/global-planner/adjust", response_model=GlobalAdjustOut)
def adjust_timetable(
    payload: GlobalAdjustIn,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> GlobalAdjustOut:
    return global_service.adjust_global_timetable_from_today(db, current_user, payload)


@router.post(
    "/global-planner/sessions",
    response_model=GlobalSessionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_session(
    payload: GlobalSessionCreateIn,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> GlobalSessionOut:
    return global_service.create_manual_session(db, current_user, payload)


@router.patch("/global-planner/sessions/{session_id}", response_model=GlobalSessionOut)
def update_session(
    session_id: uuid.UUID,
    payload: GlobalSessionUpdateIn,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> GlobalSessionOut:
    return global_service.update_global_session(db, current_user, session_id, payload)


@router.delete("/global-planner/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> Response:
    global_service.delete_global_session(db, current_user, session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
