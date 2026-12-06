"""Courses router (CRS-1..6)."""

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.enums import CourseStatus
from app.core.pagination import PageOut
from app.core.security import get_current_user
from app.modules.courses import service
from app.modules.courses.schemas import (
    CourseCreate,
    CourseOut,
    CourseProgressOut,
    CourseUpdate,
)
from app.modules.users.models import User

router = APIRouter(prefix="/api/v1/courses", tags=["courses"])


@router.post("", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
def create_course(
    payload: CourseCreate,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> CourseOut:
    """Create a course with owner enrollment and General topic (CRS-1)."""
    return service.create_course(db, current_user, payload)


@router.get("", response_model=PageOut[CourseOut])
def list_courses(
    status_filter: CourseStatus | None = Query(default=None, alias="status"),  # noqa: B008
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> PageOut[CourseOut]:
    """List owned courses (CRS-2)."""
    return service.list_courses(
        db,
        current_user,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )


@router.get("/{course_id}", response_model=CourseOut)
def get_course(
    course_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> CourseOut:
    """Get one owned course (CRS-3)."""
    return service.get_course(db, current_user, course_id)


@router.patch("/{course_id}", response_model=CourseOut)
def update_course(
    course_id: uuid.UUID,
    payload: CourseUpdate,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> CourseOut:
    """Update an owned course (CRS-4)."""
    return service.update_course(db, current_user, course_id, payload)


@router.delete("/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(
    course_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> Response:
    """Delete an owned course and all dependent data/files (CRS-5)."""
    service.delete_course(db, current_user, course_id, settings)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{course_id}/progress", response_model=CourseProgressOut)
def get_course_progress(
    course_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> CourseProgressOut:
    """Get course progress metrics (CRS-6)."""
    return service.get_course_progress(db, current_user, course_id, settings)
