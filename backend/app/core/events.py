"""Shared append-only learning event helper (docs/02_ARCHITECTURE.md §6–7)."""

import uuid

from sqlalchemy.orm import Session

from app.core.enums import EventType
from app.modules.analytics.models import LearningEvent


def record_event(
    db: Session,
    *,
    user_id: uuid.UUID,
    course_id: uuid.UUID,
    event_type: EventType,
    topic_id: uuid.UUID | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    payload: dict[str, object] | None = None,
) -> LearningEvent:
    """Append a learning_events row in the caller's active transaction."""
    event = LearningEvent(
        user_id=user_id,
        course_id=course_id,
        topic_id=topic_id,
        event_type=event_type.value,
        entity_type=entity_type,
        entity_id=entity_id,
        payload=payload or {},
    )
    db.add(event)
    return event
