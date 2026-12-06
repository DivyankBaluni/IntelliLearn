"""Study planner router (PLN-1..9)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.pagination import PageOut
from app.core.security import get_current_user
from app.modules.planner import service
from app.modules.planner.schemas import (
    StudyPlanAdjustIn,
    StudyPlanCreate,
    StudyPlanDetailOut,
    StudyPlanSummaryOut,
    StudyPlanUpdate,
    StudyTaskCreate,
    StudyTaskOut,
    StudyTaskUpdate,
)
from app.modules.users.models import User

router = APIRouter(prefix="/api/v1", tags=["planner"])


@router.post(
    "/courses/{course_id}/study-plans",
    response_model=StudyPlanDetailOut,
    status_code=status.HTTP_201_CREATED,
)
def create_study_plan(
    course_id: uuid.UUID,
    payload: StudyPlanCreate,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> StudyPlanDetailOut:
    """Create a rule-based study plan for an owned course (PLN-1)."""
    return service.create_study_plan(db, current_user, course_id, payload, settings)


@router.get("/courses/{course_id}/study-plans", response_model=PageOut[StudyPlanSummaryOut])
def list_study_plans(
    course_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> PageOut[StudyPlanSummaryOut]:
    """List study plans for an owned course (PLN-2)."""
    return service.list_study_plans(db, current_user, course_id, limit=limit, offset=offset)


@router.get("/study-plans/{plan_id}", response_model=StudyPlanDetailOut)
def get_study_plan(
    plan_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> StudyPlanDetailOut:
    """Get a study plan and its ordered tasks (PLN-3)."""
    return service.get_study_plan(db, current_user, plan_id)


@router.patch("/study-plans/{plan_id}", response_model=StudyPlanDetailOut)
def update_study_plan(
    plan_id: uuid.UUID,
    payload: StudyPlanUpdate,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> StudyPlanDetailOut:
    """Update study plan title or status (PLN-4)."""
    return service.update_study_plan(db, current_user, plan_id, payload)


@router.delete("/study-plans/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_study_plan(
    plan_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> Response:
    """Delete a study plan and its tasks (PLN-5)."""
    service.delete_study_plan(db, current_user, plan_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/study-plans/{plan_id}/adjust", response_model=StudyPlanDetailOut)
def adjust_study_plan(
    plan_id: uuid.UUID,
    payload: StudyPlanAdjustIn,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> StudyPlanDetailOut:
    """Re-plan pending tasks from today onward (PLN-6)."""
    return service.adjust_study_plan(db, current_user, plan_id, payload, settings)


@router.post(
    "/study-plans/{plan_id}/tasks",
    response_model=StudyTaskOut,
    status_code=status.HTTP_201_CREATED,
)
def add_manual_task(
    plan_id: uuid.UUID,
    payload: StudyTaskCreate,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> StudyTaskOut:
    """Add a manual study task to a plan (PLN-7)."""
    return service.add_manual_task(db, current_user, plan_id, payload)


@router.patch("/study-tasks/{task_id}", response_model=StudyTaskOut)
def update_task(
    task_id: uuid.UUID,
    payload: StudyTaskUpdate,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> StudyTaskOut:
    """Update a study task (PLN-8)."""
    return service.update_task(db, current_user, task_id, payload)


@router.delete("/study-tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> Response:
    """Delete a study task (PLN-9)."""
    service.delete_task(db, current_user, task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
