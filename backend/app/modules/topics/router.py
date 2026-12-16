"""Topics router (TOP-1..6)."""

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import get_current_user
from app.modules.topics import service
from app.modules.topics.schemas import (
    ExamEvidenceRefreshOut,
    TopicCreate,
    TopicListOut,
    TopicMergeIn,
    TopicOut,
    TopicPrerequisitesIn,
    TopicUpdate,
)
from app.modules.users.models import User

router = APIRouter(prefix="/api/v1", tags=["topics"])


@router.post(
    "/courses/{course_id}/topics",
    response_model=TopicOut,
    status_code=status.HTTP_201_CREATED,
)
def create_topic(
    course_id: uuid.UUID,
    payload: TopicCreate,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> TopicOut:
    """Create a topic inside an owned course (TOP-1)."""
    return service.create_topic(db, current_user, course_id, payload)


@router.get("/courses/{course_id}/topics", response_model=TopicListOut)
def list_topics(
    course_id: uuid.UUID,
    tree: bool = Query(default=False),
    include_default: bool = Query(default=True),
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> TopicListOut:
    """List topics for a course, flat or nested (TOP-2)."""
    return service.list_topics(
        db,
        current_user,
        course_id,
        tree=tree,
        include_default=include_default,
    )


@router.get("/topics/{topic_id}", response_model=TopicOut)
def get_topic(
    topic_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> TopicOut:
    """Read a single owned topic (TOP-3)."""
    return service.get_topic(db, current_user, topic_id)


@router.patch("/topics/{topic_id}", response_model=TopicOut)
def update_topic(
    topic_id: uuid.UUID,
    payload: TopicUpdate,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> TopicOut:
    """Update a topic (TOP-4)."""
    return service.update_topic(db, current_user, topic_id, payload)


@router.delete("/topics/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_topic(
    topic_id: uuid.UUID,
    cascade: bool = Query(default=False),
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> Response:
    """Delete a topic (TOP-5)."""
    service.delete_topic(db, current_user, topic_id, cascade=cascade, settings=settings)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/topics/{topic_id}/prerequisites", response_model=TopicOut)
def set_prerequisites(
    topic_id: uuid.UUID,
    payload: TopicPrerequisitesIn,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> TopicOut:
    """Replace topic prerequisite set (TOP-6)."""
    return service.set_prerequisites(db, current_user, topic_id, payload)


@router.get("/topics/{topic_id}/prerequisites", response_model=TopicListOut)
def get_prerequisites(
    topic_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> TopicListOut:
    """List topic prerequisites (TOP-6)."""
    return service.get_prerequisites(db, current_user, topic_id)


@router.post("/topics/{topic_id}/merge", response_model=TopicOut)
def merge_topics(
    topic_id: uuid.UUID,
    payload: TopicMergeIn,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> TopicOut:
    """Merge a duplicate topic into target `topic_id`."""
    return service.merge_topics(db, current_user, topic_id, payload)


@router.post("/courses/{course_id}/topics/exam-evidence", response_model=ExamEvidenceRefreshOut)
def refresh_exam_evidence(
    course_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> ExamEvidenceRefreshOut:
    """Refresh Channel B external web-search exam evidence for course topics."""
    return service.refresh_external_exam_evidence(db, current_user, course_id)
