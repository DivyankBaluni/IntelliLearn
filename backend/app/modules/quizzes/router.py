"""Quizzes & attempts router (QZ-1..8)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.enums import QuizStatus
from app.core.pagination import PageOut
from app.core.security import get_current_user
from app.modules.quizzes import service
from app.modules.quizzes.schemas import (
    AttemptResultOut,
    AttemptStartOut,
    AttemptSubmitIn,
    AttemptSummaryOut,
    QuizCreate,
    QuizDetailOut,
    QuizOut,
)
from app.modules.users.models import User

router = APIRouter(prefix="/api/v1", tags=["quizzes"])


@router.post(
    "/courses/{course_id}/quizzes",
    response_model=QuizOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def generate_quiz(
    course_id: uuid.UUID,
    payload: QuizCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> QuizOut:
    """Start asynchronous quiz generation from course materials (QZ-1)."""
    quiz = service.create_quiz_job(db, current_user, course_id, payload, settings)
    background_tasks.add_task(service.run_quiz_generation, quiz.id, settings)
    return QuizOut.model_validate(quiz)


@router.get("/courses/{course_id}/quizzes", response_model=PageOut[QuizOut])
def list_quizzes(
    course_id: uuid.UUID,
    topic_id: uuid.UUID | None = Query(default=None),  # noqa: B008
    status_filter: QuizStatus | None = Query(default=None, alias="status"),  # noqa: B008
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> PageOut[QuizOut]:
    """List quizzes in an owned course (QZ-2)."""
    return service.list_quizzes(
        db,
        current_user,
        course_id,
        topic_id=topic_id,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )


@router.get("/quizzes/{quiz_id}", response_model=QuizDetailOut)
def get_quiz(
    quiz_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> QuizDetailOut:
    """Get quiz with public questions (no answer key) (QZ-3)."""
    return service.get_quiz_detail(db, current_user, quiz_id)


@router.delete("/quizzes/{quiz_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_quiz(
    quiz_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> Response:
    """Delete an owned quiz (QZ-4)."""
    service.delete_quiz(db, current_user, quiz_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/quizzes/{quiz_id}/attempts",
    response_model=AttemptStartOut,
    status_code=status.HTTP_201_CREATED,
)
def start_attempt(
    quiz_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> AttemptStartOut:
    """Start a quiz attempt (QZ-5)."""
    return service.start_attempt(db, current_user, quiz_id)


@router.get("/quizzes/{quiz_id}/attempts", response_model=PageOut[AttemptSummaryOut])
def list_attempts(
    quiz_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> PageOut[AttemptSummaryOut]:
    """List attempts for an owned quiz (QZ-6)."""
    return service.list_attempts(db, current_user, quiz_id, limit=limit, offset=offset)


@router.get("/attempts/{attempt_id}", response_model=AttemptStartOut | AttemptResultOut)
def get_attempt(
    attempt_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> AttemptStartOut | AttemptResultOut:
    """Get attempt state or graded result if submitted (QZ-7)."""
    return service.get_attempt(db, current_user, attempt_id, settings)


@router.post("/attempts/{attempt_id}/submit", response_model=AttemptResultOut)
def submit_attempt(
    attempt_id: uuid.UUID,
    payload: AttemptSubmitIn,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> AttemptResultOut:
    """Submit and grade an in-progress attempt (QZ-8)."""
    return service.submit_attempt(db, current_user, attempt_id, payload, settings)
