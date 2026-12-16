"""Unit tests for QuizGenerationWorkflow (T-301)."""

import uuid
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.ai.llm.providers.fake import FakeLLMProvider
from app.ai.workflows.quiz_generation import (
    QuizGenerationError,
    QuizGenerationInput,
    QuizGenerationWorkflow,
)
from app.core.config import Settings
from app.core.enums import MaterialStatus, QuestionDifficulty, QuizDifficulty, QuizErrorCode
from app.modules.courses.models import Course
from app.modules.materials.models import DocumentChunk, Material
from app.modules.topics.models import Topic
from app.modules.users.models import User


def _seed_ready_course(db: Session) -> tuple[Course, Topic, DocumentChunk]:
    user = User(email=f"qg-{uuid.uuid4()}@test.local", display_name="Student")
    db.add(user)
    db.flush()

    course = Course(owner_id=user.id, title=f"Quiz Course {uuid.uuid4()}")
    db.add(course)
    db.flush()

    topic = Topic(course_id=course.id, title="Scheduling", position=0, is_default=True)
    db.add(topic)
    db.flush()

    mat = Material(
        course_id=course.id,
        topic_id=topic.id,
        uploaded_by=user.id,
        title="os_sched",
        original_filename="os_sched.pdf",
        storage_path=f"uploads/{uuid.uuid4()}.pdf",
        file_size_bytes=512,
        sha256=uuid.uuid4().hex + uuid.uuid4().hex,
        status=MaterialStatus.READY.value,
        chunk_count=1,
    )
    db.add(mat)
    db.flush()

    chunk = DocumentChunk(
        material_id=mat.id,
        course_id=course.id,
        chunk_index=0,
        content="FCFS scheduling executes processes in arrival order and can cause convoy effect.",
        word_count=12,
        page_start=25,
        page_end=25,
        embedding_model="fake-minilm-384",
    )
    db.add(chunk)
    db.flush()
    return course, topic, chunk


def test_quiz_generation_validates_regenerates_and_shuffles(
    db_tx: Session, test_settings: Settings, tmp_path: Path
) -> None:
    course, topic, chunk = _seed_ready_course(db_tx)
    provider = FakeLLMProvider()
    # First batch has 1 invalid (duplicate options) + 1 valid; second batch supplies the 2nd valid
    provider.script(
        [
            {
                "questions": [
                    {
                        "question_text": "What effect can FCFS cause?",
                        "options": ["Same", "same", "Other", "Another"],
                        "correct_index": 0,
                        "explanation": "From S1.",
                        "difficulty": "easy",
                        "source_labels": ["S1"],
                    },
                    {
                        "question_text": "In what order does FCFS execute processes?",
                        "options": [
                            "Arrival order",
                            "Shortest burst first",
                            "Highest priority",
                            "Random order",
                        ],
                        "correct_index": 0,
                        "explanation": "FCFS runs in arrival order [S1].",
                        "difficulty": "easy",
                        "source_labels": ["S1"],
                    },
                ]
            },
            {
                "questions": [
                    {
                        "question_text": "Which phenomenon is associated with FCFS scheduling?",
                        "options": [
                            "Convoy effect",
                            "Belady anomaly",
                            "Thrashing",
                            "Page fault",
                        ],
                        "correct_index": 0,
                        "explanation": "FCFS can cause the convoy effect [S1].",
                        "difficulty": "medium",
                        "source_labels": ["S1"],
                    }
                ]
            },
        ]
    )

    wf = QuizGenerationWorkflow(provider=provider, settings=test_settings)
    res = wf.run(
        db_tx,
        QuizGenerationInput(
            course_id=course.id,
            requested_count=2,
            difficulty=QuizDifficulty.MIXED,
            seed=42,
        ),
    )

    assert len(res.questions) == 2
    assert res.questions[0].topic_id == topic.id
    assert res.questions[0].source_chunk_ids == [chunk.id]
    assert res.questions[0].options[res.questions[0].correct_index] == "Arrival order"
    assert res.questions[1].options[res.questions[1].correct_index] == "Convoy effect"


def test_quiz_generation_fails_when_insufficient_valid_questions(
    db_tx: Session, test_settings: Settings
) -> None:
    course, _, _ = _seed_ready_course(db_tx)
    provider = FakeLLMProvider()
    invalid_batch = {
        "questions": [
            {
                "question_text": "Bad question with unknown source?",
                "options": ["A", "B", "C", "D"],
                "correct_index": 0,
                "explanation": "No valid label.",
                "difficulty": "easy",
                "source_labels": ["S99"],
            }
        ]
    }
    provider.script([invalid_batch, invalid_batch, invalid_batch, invalid_batch])

    wf = QuizGenerationWorkflow(provider=provider, settings=test_settings)
    with pytest.raises(QuizGenerationError) as exc_info:
        wf.run(db_tx, QuizGenerationInput(course_id=course.id, requested_count=2, seed=7))
    assert exc_info.value.code == QuizErrorCode.INSUFFICIENT_VALID_QUESTIONS


def test_quiz_generation_rejects_ungrounded_and_insufficient_material_for_real_provider(
    db_tx: Session, test_settings: Settings
) -> None:
    course, _, _ = _seed_ready_course(db_tx)
    provider = FakeLLMProvider()
    provider.name = "groq"

    # Sparse material (12 words) asking for 5 questions fails sufficiency check before LLM call
    wf = QuizGenerationWorkflow(provider=provider, settings=test_settings)
    with pytest.raises(QuizGenerationError) as exc_info:
        wf.run(db_tx, QuizGenerationInput(course_id=course.id, requested_count=5, seed=7))
    assert exc_info.value.code == QuizErrorCode.INSUFFICIENT_VALID_QUESTIONS
    assert provider.calls == []

    # Off-material question (no content overlap with cited chunk) is rejected for real providers
    ungrounded_batch = {
        "questions": [
            {
                "question_text": "Which planet is closest to the Sun?",
                "options": ["Mercury", "Venus", "Earth", "Mars"],
                "correct_index": 0,
                "explanation": "Astronomy fact.",
                "difficulty": "easy",
                "source_labels": ["S1"],
            }
        ]
    }
    provider.script([ungrounded_batch, ungrounded_batch, ungrounded_batch])
    with pytest.raises(QuizGenerationError) as exc_info2:
        wf.run(db_tx, QuizGenerationInput(course_id=course.id, requested_count=1, seed=7))
    assert exc_info2.value.code == QuizErrorCode.INSUFFICIENT_VALID_QUESTIONS


def test_quiz_generation_respects_general_knowledge_flag_and_difficulty(
    db_tx: Session, test_settings: Settings
) -> None:
    course, _, chunk = _seed_ready_course(db_tx)
    chunk.content = (
        "Paging divides virtual memory into fixed-size pages and frames for address translation."
    )
    chunk.word_count = 20
    db_tx.flush()

    provider = FakeLLMProvider()
    provider.name = "groq"

    # Non-mixed difficulty rejects mismatched difficulty on early round, accepts on retry
    wrong_diff = {
        "questions": [
            {
                "question_text": "What does paging divide virtual memory into?",
                "options": ["Pages and frames", "Segments", "Tracks", "Cylinders"],
                "correct_index": 0,
                "explanation": "Paging divides virtual memory into pages and frames [S1].",
                "difficulty": "easy",
                "source_labels": ["S1"],
            }
        ]
    }
    right_diff = {
        "questions": [
            {
                "question_text": (
                    "Why does paging split virtual memory into fixed-size pages and frames?"
                ),
                "options": [
                    "To map virtual pages to physical frames",
                    "To sort disks",
                    "To compile C",
                    "To schedule threads",
                ],
                "correct_index": 0,
                "explanation": (
                    "Paging divides virtual memory into fixed-size pages and frames [S1]."
                ),
                "difficulty": "hard",
                "source_labels": ["S1"],
            }
        ]
    }
    provider.script([wrong_diff, right_diff])
    wf = QuizGenerationWorkflow(provider=provider, settings=test_settings)
    res_strict = wf.run(
        db_tx,
        QuizGenerationInput(
            course_id=course.id,
            requested_count=1,
            difficulty=QuizDifficulty.HARD,
            allow_general_knowledge=False,
            seed=11,
        ),
    )
    assert len(res_strict.questions) == 1
    assert res_strict.questions[0].difficulty == QuestionDifficulty.HARD
    assert "STRICT SOURCE-ONLY" in provider.calls[0]["messages"][0].content

    # When allow_general_knowledge=True, prompt enables coverage-gap fallback only
    provider.calls.clear()
    provider.script([right_diff])
    res_fallback = wf.run(
        db_tx,
        QuizGenerationInput(
            course_id=course.id,
            requested_count=1,
            difficulty=QuizDifficulty.HARD,
            allow_general_knowledge=True,
            seed=11,
        ),
    )
    assert len(res_fallback.questions) == 1
    assert "COVERAGE-GAP FALLBACK ENABLED" in provider.calls[0]["messages"][0].content
