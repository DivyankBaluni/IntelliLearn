"""Quizzes & attempts service: async generation, deterministic grading, mastery update."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy import create_engine, func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.ai.llm.base import LLMAuthenticationError, LLMNotConfigured
from app.ai.workflows.mastery import MasteryWorkflow
from app.ai.workflows.quiz_generation import (
    QuizGenerationError,
    QuizGenerationInput,
    QuizGenerationWorkflow,
)
from app.core.config import Settings
from app.core.db import get_session_factory
from app.core.enums import (
    AttemptStatus,
    EventType,
    MaterialStatus,
    QuizDifficulty,
    QuizErrorCode,
    QuizStatus,
)
from app.core.errors import (
    ConflictError,
    NotFoundError,
    ServiceUnavailableError,
    ValidationFailedError,
)
from app.core.events import record_event
from app.core.logging import get_logger
from app.core.pagination import PageOut
from app.modules.courses.models import Course
from app.modules.materials.models import DocumentChunk, Material
from app.modules.quizzes.models import AttemptAnswer, Question, Quiz, QuizAttempt
from app.modules.quizzes.schemas import (
    AttemptResultOut,
    AttemptStartOut,
    AttemptSubmitIn,
    AttemptSummaryOut,
    GradedQuestionResultOut,
    MasteryUpdateOut,
    QuizCreate,
    QuizDetailOut,
    QuizOut,
    QuizQuestionPublicOut,
    TopicBreakdownOut,
)
from app.modules.topics.models import Topic
from app.modules.users.byok import resolve_user_llm_provider
from app.modules.users.models import User

logger = get_logger(__name__)


def _require_owned_course(db: Session, current_user: User, course_id: uuid.UUID) -> Course:
    course = db.execute(
        select(Course).where(Course.id == course_id, Course.owner_id == current_user.id)
    ).scalar_one_or_none()
    if course is None:
        raise NotFoundError("Course not found.", code="course_not_found")
    return course


def _require_owned_quiz(db: Session, current_user: User, quiz_id: uuid.UUID) -> Quiz:
    quiz = db.execute(
        select(Quiz).where(Quiz.id == quiz_id, Quiz.user_id == current_user.id)
    ).scalar_one_or_none()
    if quiz is None:
        raise NotFoundError("Quiz not found.", code="quiz_not_found")
    return quiz


def _require_owned_attempt(db: Session, current_user: User, attempt_id: uuid.UUID) -> QuizAttempt:
    attempt = db.execute(
        select(QuizAttempt).where(
            QuizAttempt.id == attempt_id,
            QuizAttempt.user_id == current_user.id,
        )
    ).scalar_one_or_none()
    if attempt is None:
        raise NotFoundError("Attempt not found.", code="attempt_not_found")
    return attempt


def create_quiz_job(
    db: Session,
    current_user: User,
    course_id: uuid.UUID,
    payload: QuizCreate,
    settings: Settings,
) -> Quiz:
    """Validate scope & LLM configuration, then create generating quiz row (QZ-1)."""
    course = _require_owned_course(db, current_user, course_id)

    topic_title: str | None = None
    if payload.topic_id is not None:
        topic = db.execute(
            select(Topic).where(Topic.id == payload.topic_id, Topic.course_id == course_id)
        ).scalar_one_or_none()
        if topic is None:
            raise NotFoundError("Topic not found.", code="topic_not_found")
        topic_title = topic.title

    if payload.material_ids:
        mats = list(
            db.execute(
                select(Material).where(
                    Material.course_id == course_id,
                    Material.id.in_(payload.material_ids),
                )
            )
            .scalars()
            .all()
        )
        if len(mats) != len(set(payload.material_ids)):
            raise NotFoundError("One or more materials not found.", code="material_not_found")
        if any(m.status != MaterialStatus.READY.value for m in mats):
            raise ConflictError(
                "One or more selected materials are not ready yet.",
                code="material_not_ready",
            )
    else:
        ready_stmt = (
            select(func.count())
            .select_from(Material)
            .where(
                Material.course_id == course_id,
                Material.status == MaterialStatus.READY.value,
            )
        )
        if payload.topic_id is not None:
            source_mids = []
            topic_row = db.get(Topic, payload.topic_id)
            if topic_row is not None and topic_row.course_id == course_id:
                for entry in topic_row.source_pages or []:
                    raw_mid = entry.get("material_id")
                    if raw_mid:
                        try:
                            source_mids.append(uuid.UUID(str(raw_mid)))
                        except ValueError:
                            continue
            cond = (DocumentChunk.topic_id == payload.topic_id) | (
                DocumentChunk.topic_id.is_(None) & (Material.topic_id == payload.topic_id)
            )
            if source_mids:
                cond = cond | Material.id.in_(source_mids)
            ready_stmt = (
                select(func.count(func.distinct(Material.id)))
                .select_from(Material)
                .outerjoin(DocumentChunk, DocumentChunk.material_id == Material.id)
                .where(
                    Material.course_id == course_id,
                    Material.status == MaterialStatus.READY.value,
                    cond,
                )
            )
        if int(db.execute(ready_stmt).scalar_one() or 0) == 0:
            raise ConflictError(
                "Upload and process at least one material before generating a quiz.",
                code="no_ready_material",
            )

    try:
        resolve_user_llm_provider(db, current_user.id, settings)
    except LLMNotConfigured as exc:
        raise ServiceUnavailableError(str(exc), code="llm_not_configured") from exc

    default_title = (f"{topic_title} Quiz" if topic_title else f"{course.title} Practice Quiz")[
        :200
    ]
    quiz = Quiz(
        user_id=current_user.id,
        course_id=course_id,
        topic_id=payload.topic_id,
        title=(payload.title.strip() if payload.title else default_title),
        difficulty=payload.difficulty.value,
        requested_count=payload.num_questions,
        status=QuizStatus.GENERATING.value,
        generation_params={
            "topic_id": str(payload.topic_id) if payload.topic_id else None,
            "material_ids": [str(mid) for mid in (payload.material_ids or [])],
            "allow_general_knowledge": bool(payload.allow_general_knowledge),
        },
    )
    db.add(quiz)
    db.commit()
    db.refresh(quiz)
    return quiz


def run_quiz_generation(
    quiz_id: uuid.UUID,
    settings: Settings,
    session_factory: sessionmaker[Session] | None = None,
) -> None:
    """Background task: claim generating quiz, run QuizGenerationWorkflow, persist atomically."""
    temp_engine = None
    if session_factory is None:
        if settings.environment == "test":
            temp_engine = create_engine(settings.test_database_url, pool_pre_ping=True, future=True)
            session_factory = sessionmaker(
                bind=temp_engine, autoflush=False, autocommit=False, expire_on_commit=False
            )
        else:
            session_factory = get_session_factory()
    try:
        _run_quiz_generation_with_factory(quiz_id, settings, session_factory)
    finally:
        if temp_engine is not None:
            temp_engine.dispose()


def _run_quiz_generation_with_factory(
    quiz_id: uuid.UUID,
    settings: Settings,
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory() as db:
        quiz = db.get(Quiz, quiz_id)
        if quiz is None or quiz.status != QuizStatus.GENERATING.value:
            return

        # Idempotent claim check
        claimed_id = db.execute(
            update(Quiz)
            .where(Quiz.id == quiz_id, Quiz.status == QuizStatus.GENERATING.value)
            .values(updated_at=func.now())
            .returning(Quiz.id)
        ).scalar_one_or_none()
        if claimed_id is None:
            db.rollback()
            return
        db.commit()

        raw_params = quiz.generation_params or {}
        raw_mids = raw_params.get("material_ids")
        material_ids = (
            [uuid.UUID(str(mid)) for mid in raw_mids]
            if isinstance(raw_mids, list) and raw_mids
            else None
        )

        try:
            provider = resolve_user_llm_provider(db, quiz.user_id, settings)
            workflow = QuizGenerationWorkflow(provider=provider, settings=settings)
            result = workflow.run(
                db,
                QuizGenerationInput(
                    course_id=quiz.course_id,
                    requested_count=quiz.requested_count,
                    difficulty=QuizDifficulty(quiz.difficulty),
                    topic_id=quiz.topic_id,
                    material_ids=material_ids,
                    allow_general_knowledge=bool(raw_params.get("allow_general_knowledge", False)),
                ),
            )
        except (LLMNotConfigured, LLMAuthenticationError) as exc:
            quiz = db.get(Quiz, quiz_id)
            if quiz is not None:
                quiz.status = QuizStatus.FAILED.value
                quiz.error_code = QuizErrorCode.LLM_UNAVAILABLE.value
                quiz.error_message = str(exc)
                db.commit()
            return
        except QuizGenerationError as exc:
            quiz = db.get(Quiz, quiz_id)
            if quiz is not None:
                quiz.status = QuizStatus.FAILED.value
                quiz.error_code = exc.code.value
                quiz.error_message = str(exc)
                db.commit()
            return
        except Exception as exc:  # pragma: no cover - defensive fallback
            logger.exception("quiz_generation_unexpected_error", quiz_id=str(quiz_id))
            quiz = db.get(Quiz, quiz_id)
            if quiz is not None:
                quiz.status = QuizStatus.FAILED.value
                quiz.error_code = QuizErrorCode.INTERNAL_ERROR.value
                quiz.error_message = str(exc)[:500]
                db.commit()
            return

        quiz = db.get(Quiz, quiz_id)
        if quiz is None:
            return

        for q in result.questions:
            db.add(
                Question(
                    quiz_id=quiz.id,
                    topic_id=q.topic_id,
                    position=q.position,
                    question_text=q.question_text,
                    options=q.options,
                    correct_index=q.correct_index,
                    explanation=q.explanation,
                    difficulty=q.difficulty.value,
                    source_chunk_ids=q.source_chunk_ids,
                    validation={"valid": True},
                )
            )
        quiz.status = QuizStatus.READY.value
        quiz.llm_provider = result.llm_provider
        quiz.llm_model = result.llm_model
        quiz.prompt_version = result.prompt_version
        quiz.generation_params = {
            **(quiz.generation_params or {}),
            "seed": result.seed,
            "difficulty_mix": result.difficulty_mix,
        }
        record_event(
            db,
            user_id=quiz.user_id,
            course_id=quiz.course_id,
            topic_id=quiz.topic_id,
            event_type=EventType.QUIZ_GENERATED,
            entity_type="quiz",
            entity_id=quiz.id,
            payload={"count": len(result.questions), "difficulty": quiz.difficulty},
        )
        db.commit()


def list_quizzes(
    db: Session,
    current_user: User,
    course_id: uuid.UUID,
    *,
    topic_id: uuid.UUID | None = None,
    status_filter: QuizStatus | None = None,
    limit: int = 20,
    offset: int = 0,
) -> PageOut[QuizOut]:
    """List user's quizzes in a course (QZ-2)."""
    _require_owned_course(db, current_user, course_id)
    base = select(Quiz).where(Quiz.course_id == course_id, Quiz.user_id == current_user.id)
    if topic_id is not None:
        base = base.where(Quiz.topic_id == topic_id)
    if status_filter is not None:
        base = base.where(Quiz.status == status_filter.value)

    total = int(db.execute(select(func.count()).select_from(base.subquery())).scalar_one() or 0)
    rows = (
        db.execute(base.order_by(Quiz.created_at.desc()).limit(limit).offset(offset))
        .scalars()
        .all()
    )
    return PageOut[QuizOut](
        items=[QuizOut.model_validate(q) for q in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_quiz_detail(
    db: Session,
    current_user: User,
    quiz_id: uuid.UUID,
) -> QuizDetailOut:
    """Get quiz with public questions only (never correct_index or explanation) (QZ-3)."""
    quiz = _require_owned_quiz(db, current_user, quiz_id)
    questions: list[QuizQuestionPublicOut] = []
    if quiz.status == QuizStatus.READY.value:
        q_rows = (
            db.execute(
                select(Question)
                .where(Question.quiz_id == quiz.id)
                .order_by(Question.position.asc())
            )
            .scalars()
            .all()
        )
        questions = [QuizQuestionPublicOut.model_validate(q) for q in q_rows]
    out = QuizOut.model_validate(quiz)
    return QuizDetailOut(**out.model_dump(), questions=questions)


def delete_quiz(db: Session, current_user: User, quiz_id: uuid.UUID) -> None:
    """Delete an owned quiz (QZ-4)."""
    quiz = _require_owned_quiz(db, current_user, quiz_id)
    db.delete(quiz)
    db.commit()


def start_attempt(
    db: Session,
    current_user: User,
    quiz_id: uuid.UUID,
) -> AttemptStartOut:
    """Start a quiz attempt if ready and no open attempt exists (QZ-5)."""
    quiz = _require_owned_quiz(db, current_user, quiz_id)
    if quiz.status != QuizStatus.READY.value:
        raise ConflictError("Quiz is not ready for attempts yet.", code="quiz_not_ready")

    existing = db.execute(
        select(QuizAttempt).where(
            QuizAttempt.quiz_id == quiz.id,
            QuizAttempt.user_id == current_user.id,
            QuizAttempt.status == AttemptStatus.IN_PROGRESS.value,
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise ConflictError(
            "An attempt is already in progress for this quiz.",
            code="attempt_in_progress",
            details={"attempt_id": str(existing.id)},
        )

    q_count = int(
        db.execute(
            select(func.count()).select_from(Question).where(Question.quiz_id == quiz.id)
        ).scalar_one()
        or 0
    )
    attempt = QuizAttempt(
        quiz_id=quiz.id,
        user_id=current_user.id,
        status=AttemptStatus.IN_PROGRESS.value,
        max_score=q_count,
    )
    db.add(attempt)
    db.flush()
    record_event(
        db,
        user_id=current_user.id,
        course_id=quiz.course_id,
        topic_id=quiz.topic_id,
        event_type=EventType.QUIZ_STARTED,
        entity_type="quiz_attempt",
        entity_id=attempt.id,
        payload={"quiz_id": str(quiz.id)},
    )
    db.commit()
    db.refresh(attempt)
    return AttemptStartOut.model_validate(attempt)


def list_attempts(
    db: Session,
    current_user: User,
    quiz_id: uuid.UUID,
    *,
    limit: int = 20,
    offset: int = 0,
) -> PageOut[AttemptSummaryOut]:
    """List user's attempts for a quiz (QZ-6)."""
    quiz = _require_owned_quiz(db, current_user, quiz_id)
    base = select(QuizAttempt).where(
        QuizAttempt.quiz_id == quiz.id,
        QuizAttempt.user_id == current_user.id,
    )
    total = int(db.execute(select(func.count()).select_from(base.subquery())).scalar_one() or 0)
    rows = (
        db.execute(base.order_by(QuizAttempt.started_at.desc()).limit(limit).offset(offset))
        .scalars()
        .all()
    )
    return PageOut[AttemptSummaryOut](
        items=[AttemptSummaryOut.model_validate(a) for a in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_attempt(
    db: Session,
    current_user: User,
    attempt_id: uuid.UUID,
    settings: Settings,
) -> AttemptStartOut | AttemptResultOut:
    """Return in-progress metadata (no answers) or full graded result (QZ-7)."""
    attempt = _require_owned_attempt(db, current_user, attempt_id)
    if attempt.status == AttemptStatus.IN_PROGRESS.value:
        return AttemptStartOut.model_validate(attempt)
    return _build_submitted_result(db, current_user, attempt, settings, mastery_deltas=None)


def submit_attempt(
    db: Session,
    current_user: User,
    attempt_id: uuid.UUID,
    payload: AttemptSubmitIn,
    settings: Settings,
) -> AttemptResultOut:
    """Validate answers, grade deterministically, update mastery, and return result (QZ-8)."""
    attempt = _require_owned_attempt(db, current_user, attempt_id)
    if attempt.status == AttemptStatus.SUBMITTED.value:
        raise ConflictError(
            "This attempt has already been submitted.",
            code="attempt_already_submitted",
        )

    quiz = _require_owned_quiz(db, current_user, attempt.quiz_id)
    questions = list(
        db.execute(
            select(Question).where(Question.quiz_id == quiz.id).order_by(Question.position.asc())
        )
        .scalars()
        .all()
    )
    q_by_id = {q.id: q for q in questions}

    if len(payload.answers) > attempt.max_score:
        raise ValidationFailedError(
            "Too many answers supplied for this quiz.",
            code="invalid_answers",
        )

    seen_qids: set[uuid.UUID] = set()
    answer_by_qid: dict[uuid.UUID, tuple[int | None, int | None]] = {}
    for ans in payload.answers:
        if ans.question_id not in q_by_id:
            raise ValidationFailedError(
                "Answer references an unknown question.",
                code="invalid_answers",
            )
        if ans.question_id in seen_qids:
            raise ValidationFailedError(
                "Duplicate answer for the same question.",
                code="invalid_answers",
            )
        seen_qids.add(ans.question_id)
        answer_by_qid[ans.question_id] = (ans.selected_index, ans.time_taken_seconds)

    now = datetime.now(UTC)
    score = 0
    for q in questions:
        selected, time_taken = answer_by_qid.get(q.id, (None, None))
        is_correct = selected is not None and selected == q.correct_index
        if is_correct:
            score += 1
        db.add(
            AttemptAnswer(
                attempt_id=attempt.id,
                question_id=q.id,
                selected_index=selected,
                is_correct=is_correct,
                time_taken_seconds=time_taken,
                answered_at=now,
            )
        )

    started = (
        attempt.started_at.replace(tzinfo=UTC)
        if attempt.started_at.tzinfo is None
        else attempt.started_at.astimezone(UTC)
    )
    duration = max(0, int((now - started).total_seconds()))
    attempt.status = AttemptStatus.SUBMITTED.value
    attempt.submitted_at = now
    attempt.score = score
    attempt.duration_seconds = duration
    db.flush()

    affected_topics = [q.topic_id for q in questions]
    deltas = MasteryWorkflow().recompute_topics(
        db,
        user_id=current_user.id,
        course_id=quiz.course_id,
        topic_ids=affected_topics,
        settings=settings,
        as_of=now,
    )
    record_event(
        db,
        user_id=current_user.id,
        course_id=quiz.course_id,
        topic_id=quiz.topic_id,
        event_type=EventType.QUIZ_SUBMITTED,
        entity_type="quiz_attempt",
        entity_id=attempt.id,
        payload={"quiz_id": str(quiz.id), "score": score, "max_score": attempt.max_score},
    )
    db.commit()
    db.refresh(attempt)

    mastery_out = [
        MasteryUpdateOut(
            topic_id=d.topic_id,
            before=d.before,
            after=d.after,
            confidence=d.confidence,
            estimator=d.estimator,
        )
        for d in deltas
    ]
    return _build_submitted_result(db, current_user, attempt, settings, mastery_deltas=mastery_out)


def _build_submitted_result(
    db: Session,
    current_user: User,
    attempt: QuizAttempt,
    settings: Settings,
    *,
    mastery_deltas: list[MasteryUpdateOut] | None,
) -> AttemptResultOut:
    quiz = _require_owned_quiz(db, current_user, attempt.quiz_id)
    questions = list(
        db.execute(
            select(Question).where(Question.quiz_id == quiz.id).order_by(Question.position.asc())
        )
        .scalars()
        .all()
    )
    answers_by_qid = {
        a.question_id: a
        for a in db.execute(select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id))
        .scalars()
        .all()
    }
    topic_titles: dict[uuid.UUID, str] = {
        row[0]: str(row[1])
        for row in db.execute(
            select(Topic.id, Topic.title).where(Topic.course_id == quiz.course_id)
        ).all()
    }

    results: list[GradedQuestionResultOut] = []
    topic_stats: dict[uuid.UUID, list[int]] = defaultdict(lambda: [0, 0])
    for q in questions:
        ans = answers_by_qid.get(q.id)
        selected = ans.selected_index if ans is not None else None
        is_correct = bool(ans.is_correct) if ans is not None else False
        topic_stats[q.topic_id][1] += 1
        if is_correct:
            topic_stats[q.topic_id][0] += 1
        results.append(
            GradedQuestionResultOut(
                question_id=q.id,
                question_text=q.question_text,
                options=list(q.options),
                selected_index=selected,
                correct_index=q.correct_index,
                is_correct=is_correct,
                explanation=q.explanation,
                topic_id=q.topic_id,
                source_chunk_ids=list(q.source_chunk_ids),
            )
        )

    breakdown = [
        TopicBreakdownOut(
            topic_id=tid,
            topic_title=topic_titles.get(tid, "Topic"),
            correct=counts[0],
            total=counts[1],
        )
        for tid, counts in topic_stats.items()
    ]

    if mastery_deltas is None:
        deltas = MasteryWorkflow().recompute_topics(
            db,
            user_id=current_user.id,
            course_id=quiz.course_id,
            topic_ids=list(topic_stats.keys()),
            settings=settings,
        )
        mastery_deltas = [
            MasteryUpdateOut(
                topic_id=d.topic_id,
                before=d.after,
                after=d.after,
                confidence=d.confidence,
                estimator=d.estimator,
            )
            for d in deltas
        ]

    score = int(attempt.score or 0)
    max_score = int(attempt.max_score or 0)
    pct = round((score / max_score) * 100.0, 2) if max_score > 0 else 0.0

    return AttemptResultOut(
        attempt_id=attempt.id,
        quiz_id=quiz.id,
        status=AttemptStatus.SUBMITTED,
        score=score,
        max_score=max_score,
        percentage=pct,
        duration_seconds=int(attempt.duration_seconds or 0),
        results=results,
        topic_breakdown=breakdown,
        mastery_update=mastery_deltas,
    )
