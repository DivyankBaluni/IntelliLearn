"""Study Partner service: conversation CRUD, ownership, and grounded Q&A (SP-1..6)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.ai.llm.base import (
    LLMAuthenticationError,
    LLMContentBlocked,
    LLMError,
    LLMInvalidOutput,
    LLMNotConfigured,
    LLMProvider,
)
from app.ai.workflows.study_partner import StudyPartnerInput, StudyPartnerWorkflow
from app.core.config import Settings
from app.core.enums import EventType, MaterialStatus, MessageMode, MessageRole, MessageStatus
from app.core.errors import (
    ConflictError,
    NotFoundError,
    ServiceUnavailableError,
    UpstreamError,
    ValidationFailedError,
)
from app.core.events import record_event
from app.core.pagination import PageOut
from app.modules.courses.service import get_owned_course
from app.modules.materials.models import Material
from app.modules.study_partner.models import Conversation, Message, MessageSource
from app.modules.study_partner.schemas import (
    AskRequest,
    AskResponseOut,
    ConversationCreate,
    ConversationDetailOut,
    ConversationOut,
    ConversationUpdate,
    MessageOut,
    MessageSourceOut,
)
from app.modules.topics.models import Topic
from app.modules.users.byok import resolve_user_llm_provider
from app.modules.users.models import User
from app.rag.retriever import CourseRetriever
from app.rag.runtime import get_embedder, get_vector_store
from app.rag.vector_store import VectorStoreError

_SNIPPET_MAX_CHARS = 500


def get_owned_conversation(db: Session, user: User, conversation_id: uuid.UUID) -> Conversation:
    """Return conversation if owned by user (and course owned); raise 404 otherwise."""
    conv = db.get(Conversation, conversation_id)
    if conv is None or conv.user_id != user.id:
        raise NotFoundError("Conversation not found.")
    get_owned_course(db, user, conv.course_id)
    return conv


def _validate_topic_in_course(
    db: Session, course_id: uuid.UUID, topic_id: uuid.UUID | None
) -> None:
    if topic_id is None:
        return
    topic = db.get(Topic, topic_id)
    if topic is None or topic.course_id != course_id:
        raise NotFoundError("Topic not found.")


def create_conversation(
    db: Session,
    user: User,
    course_id: uuid.UUID,
    payload: ConversationCreate,
) -> ConversationOut:
    """Create a new Study Partner conversation in an owned course (SP-1)."""
    get_owned_course(db, user, course_id)
    _validate_topic_in_course(db, course_id, payload.topic_id)

    conv = Conversation(
        user_id=user.id,
        course_id=course_id,
        topic_id=payload.topic_id,
        title=payload.title,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return ConversationOut.model_validate(conv)


def list_conversations(
    db: Session,
    user: User,
    course_id: uuid.UUID,
    *,
    limit: int = 20,
    offset: int = 0,
) -> PageOut[ConversationOut]:
    """List owned conversations for a course, latest first (SP-2)."""
    get_owned_course(db, user, course_id)
    where = [Conversation.user_id == user.id, Conversation.course_id == course_id]
    total = int(
        db.execute(select(func.count()).select_from(Conversation).where(*where)).scalar_one() or 0
    )
    rows = (
        db.execute(
            select(Conversation)
            .where(*where)
            .order_by(Conversation.updated_at.desc(), Conversation.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return PageOut[ConversationOut](
        items=[ConversationOut.model_validate(c) for c in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_conversation_detail(
    db: Session,
    user: User,
    conversation_id: uuid.UUID,
    *,
    limit: int = 50,
    offset: int = 0,
) -> ConversationDetailOut:
    """Read an owned conversation with paginated messages oldest-first (SP-3)."""
    conv = get_owned_conversation(db, user, conversation_id)
    total = int(
        db.execute(
            select(func.count()).select_from(Message).where(Message.conversation_id == conv.id)
        ).scalar_one()
        or 0
    )
    msgs = (
        db.execute(
            select(Message)
            .options(selectinload(Message.sources))
            .where(Message.conversation_id == conv.id)
            .order_by(Message.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    msg_items = [
        MessageOut(
            id=m.id,
            role=m.role,
            content=m.content,
            mode=m.mode,
            grounded=m.grounded,
            status=m.status,
            created_at=m.created_at,
            sources=[
                MessageSourceOut.model_validate(s) for s in sorted(m.sources, key=lambda s: s.rank)
            ],
        )
        for m in msgs
    ]
    return ConversationDetailOut(
        id=conv.id,
        course_id=conv.course_id,
        topic_id=conv.topic_id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=PageOut[MessageOut](
            items=msg_items,
            total=total,
            limit=limit,
            offset=offset,
        ),
    )


def update_conversation(
    db: Session,
    user: User,
    conversation_id: uuid.UUID,
    payload: ConversationUpdate,
) -> ConversationOut:
    """Rename an owned conversation (SP-4)."""
    conv = get_owned_conversation(db, user, conversation_id)
    conv.title = payload.title
    db.commit()
    db.refresh(conv)
    return ConversationOut.model_validate(conv)


def delete_conversation(
    db: Session,
    user: User,
    conversation_id: uuid.UUID,
) -> None:
    """Delete an owned conversation and its messages/sources (SP-5)."""
    conv = get_owned_conversation(db, user, conversation_id)
    db.delete(conv)
    db.commit()


def ask_question(
    db: Session,
    user: User,
    conversation_id: uuid.UUID,
    payload: AskRequest,
    *,
    settings: Settings,
    llm_provider: LLMProvider | None = None,
) -> AskResponseOut:
    """Run grounded Study Partner Q&A/explain and persist messages + sources (SP-6)."""
    if payload.mode == MessageMode.SUMMARIZE:
        raise ValidationFailedError(
            "Summarize mode is deferred (T-207).",
            code="mode_not_supported",
        )

    conv = get_owned_conversation(db, user, conversation_id)
    effective_topic_id = payload.topic_id if payload.topic_id is not None else conv.topic_id
    _validate_topic_in_course(db, conv.course_id, effective_topic_id)

    # Verify course has at least one ready material (409 no_ready_material)
    ready_count = int(
        db.execute(
            select(func.count())
            .select_from(Material)
            .where(
                Material.course_id == conv.course_id,
                Material.status == MaterialStatus.READY.value,
            )
        ).scalar_one()
        or 0
    )
    if ready_count == 0:
        raise ConflictError(
            "No ready materials in this course. Upload and wait for processing to finish.",
            code="no_ready_material",
        )

    # Validate explicit material_ids belong to course and are ready
    material_ids = list(dict.fromkeys(payload.material_ids))
    if material_ids:
        mats = list(
            db.execute(
                select(Material).where(
                    Material.id.in_(material_ids),
                    Material.course_id == conv.course_id,
                )
            )
            .scalars()
            .all()
        )
        if len(mats) != len(material_ids):
            raise NotFoundError("One or more requested materials were not found.")
        if any(m.status != MaterialStatus.READY.value for m in mats):
            raise ValidationFailedError(
                "All selected materials must be in ready state.",
                code="material_not_ready",
            )

    try:
        provider = llm_provider or resolve_user_llm_provider(db, user.id, settings)
    except LLMNotConfigured as exc:
        raise ServiceUnavailableError(
            str(exc),
            code="llm_not_configured",
        ) from exc

    # Gather prior completed turns before inserting current user message
    prior_rows = db.execute(
        select(Message.role, Message.content)
        .where(
            Message.conversation_id == conv.id,
            Message.status == MessageStatus.COMPLETED.value,
        )
        .order_by(Message.created_at.desc())
        .limit(max(0, settings.chat_history_turns * 2))
    ).all()
    history_turns = [(str(role), str(content)) for role, content in reversed(prior_rows)]

    user_msg = Message(
        conversation_id=conv.id,
        role=MessageRole.USER.value,
        content=payload.content,
        mode=payload.mode.value,
        status=MessageStatus.COMPLETED.value,
    )
    db.add(user_msg)
    if conv.title is None:
        conv.title = payload.content[:60].strip()
    conv.updated_at = datetime.now(UTC)
    db.flush()

    retriever = CourseRetriever(
        embedder=get_embedder(settings),
        vector_store=get_vector_store(settings),
        settings=settings,
    )
    workflow = StudyPartnerWorkflow(
        provider=provider,
        retriever=retriever,
        settings=settings,
    )

    try:
        result = workflow.run(
            db,
            StudyPartnerInput(
                course_id=conv.course_id,
                query=payload.content,
                mode=payload.mode,
                topic_id=effective_topic_id,
                material_ids=material_ids or None,
                allow_general_knowledge=payload.allow_general_knowledge,
                history_turns=history_turns,
            ),
        )
    except VectorStoreError as exc:
        db.rollback()
        raise ServiceUnavailableError(
            "Course vector index is temporarily unavailable.",
            code="index_unavailable",
        ) from exc
    except LLMInvalidOutput as exc:
        user_msg.status = MessageStatus.FAILED.value
        db.commit()
        raise UpstreamError(
            "LLM returned invalid structured output.",
            code="llm_invalid_output",
            details={"reason": exc.reason} if exc.reason else None,
        ) from exc
    except LLMContentBlocked as exc:
        user_msg.status = MessageStatus.FAILED.value
        db.commit()
        raise UpstreamError(
            "LLM provider blocked the response.",
            code="llm_unavailable",
            details={"reason": exc.reason} if exc.reason else None,
        ) from exc
    except LLMAuthenticationError as exc:
        user_msg.status = MessageStatus.FAILED.value
        db.commit()
        raise UpstreamError(
            str(exc),
            code="llm_auth_failed",
        ) from exc
    except LLMError as exc:
        user_msg.status = MessageStatus.FAILED.value
        db.commit()
        raise UpstreamError(
            "LLM provider is currently unavailable.",
            code="llm_unavailable",
        ) from exc

    assistant_msg = Message(
        conversation_id=conv.id,
        role=MessageRole.ASSISTANT.value,
        content=result.answer,
        mode=payload.mode.value,
        grounded=result.grounded,
        status=MessageStatus.COMPLETED.value,
        llm_provider=result.llm_provider,
        llm_model=result.llm_model,
        prompt_version=result.prompt_version,
        latency_ms=result.latency_ms,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        metadata_=result.metadata,
    )
    db.add(assistant_msg)
    db.flush()

    source_rows = [
        MessageSource(
            message_id=assistant_msg.id,
            chunk_id=src.chunk_id,
            material_id=src.material_id,
            rank=src.rank,
            label=src.label,
            score=src.score,
            cited=(src.label in result.cited_labels),
            material_title=src.material_title,
            page_start=src.page_start,
            page_end=src.page_end,
            snippet=src.content[:_SNIPPET_MAX_CHARS],
        )
        for src in result.sources
    ]
    if source_rows:
        db.add_all(source_rows)

    record_event(
        db,
        user_id=user.id,
        course_id=conv.course_id,
        topic_id=effective_topic_id,
        event_type=EventType.QUESTION_ASKED,
        entity_type="message",
        entity_id=assistant_msg.id,
        payload={
            "mode": payload.mode.value,
            "grounded": result.grounded,
            "sources_count": len(source_rows),
        },
    )
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return AskResponseOut(
        user_message=MessageOut(
            id=user_msg.id,
            role=user_msg.role,
            content=user_msg.content,
            mode=user_msg.mode,
            grounded=user_msg.grounded,
            status=user_msg.status,
            created_at=user_msg.created_at,
            sources=[],
        ),
        assistant_message=MessageOut(
            id=assistant_msg.id,
            role=assistant_msg.role,
            content=assistant_msg.content,
            mode=assistant_msg.mode,
            grounded=assistant_msg.grounded,
            status=assistant_msg.status,
            created_at=assistant_msg.created_at,
            sources=[MessageSourceOut.model_validate(s) for s in source_rows],
        ),
    )
