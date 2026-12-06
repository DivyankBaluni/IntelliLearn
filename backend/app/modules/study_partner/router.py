"""Study Partner router (SP-1..6)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.ai.llm.base import LLMProvider
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.pagination import PageOut
from app.core.security import get_current_user, limiter, llm_rate_limit
from app.modules.study_partner import service
from app.modules.study_partner.schemas import (
    AskRequest,
    AskResponseOut,
    ConversationCreate,
    ConversationDetailOut,
    ConversationOut,
    ConversationUpdate,
)
from app.modules.users.models import User

router = APIRouter(prefix="/api/v1", tags=["study_partner"])


def get_optional_llm_provider() -> LLMProvider | None:
    """Dependency hook allowing tests to override LLMProvider cleanly."""
    return None


@router.post(
    "/courses/{course_id}/conversations",
    response_model=ConversationOut,
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    course_id: uuid.UUID,
    payload: ConversationCreate,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> ConversationOut:
    """Create a Study Partner conversation in an owned course (SP-1)."""
    return service.create_conversation(db, current_user, course_id, payload)


@router.get("/courses/{course_id}/conversations", response_model=PageOut[ConversationOut])
def list_conversations(
    course_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> PageOut[ConversationOut]:
    """List owned conversations for a course (SP-2)."""
    return service.list_conversations(
        db,
        current_user,
        course_id,
        limit=limit,
        offset=offset,
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailOut)
def get_conversation(
    conversation_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> ConversationDetailOut:
    """Get conversation with paginated messages oldest-first and sources (SP-3)."""
    return service.get_conversation_detail(
        db,
        current_user,
        conversation_id,
        limit=limit,
        offset=offset,
    )


@router.patch("/conversations/{conversation_id}", response_model=ConversationOut)
def update_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationUpdate,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> ConversationOut:
    """Rename an owned conversation (SP-4)."""
    return service.update_conversation(db, current_user, conversation_id, payload)


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> Response:
    """Delete an owned conversation (SP-5)."""
    service.delete_conversation(db, current_user, conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=AskResponseOut,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit(llm_rate_limit)
def post_message(
    request: Request,
    response: Response,
    conversation_id: uuid.UUID,
    payload: AskRequest,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
    llm_provider: LLMProvider | None = Depends(get_optional_llm_provider),  # noqa: B008
) -> AskResponseOut:
    """Ask a question or request an explanation in a Study Partner conversation (SP-6)."""
    return service.ask_question(
        db,
        current_user,
        conversation_id,
        payload,
        settings=settings,
        llm_provider=llm_provider,
    )
