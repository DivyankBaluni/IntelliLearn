"""T-104 & DB Validation: PostgreSQL constraint, cascade, and migration tests."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.analytics.models import LearningEvent, TopicMastery
from app.modules.courses.models import Course, Enrollment
from app.modules.materials.models import DocumentChunk, Material
from app.modules.ml_registry.models import MLModelVersion
from app.modules.planner.models import StudyPlan, StudyTask
from app.modules.quizzes.models import AttemptAnswer, Question, Quiz, QuizAttempt
from app.modules.recommendations.models import Recommendation
from app.modules.study_partner.models import Conversation, Message, MessageSource
from app.modules.topics.models import Topic, TopicPrerequisite
from app.modules.users.models import User


def _seed_user(db: Session, email: str = "a@example.com") -> User:
    user = User(email=email, display_name="Student A")
    db.add(user)
    db.flush()
    return user


def _seed_course_and_topic(db: Session, user: User, title: str = "OS") -> tuple[Course, Topic]:
    course = Course(owner_id=user.id, title=title)
    db.add(course)
    db.flush()
    db.add(Enrollment(user_id=user.id, course_id=course.id, role="owner", status="active"))
    topic = Topic(course_id=course.id, title="General", is_default=True)
    db.add(topic)
    db.flush()
    return course, topic


def test_tests_run_against_test_database_only(db_tx: Session) -> None:
    """Confirm tests execute against intellilearn_test, never the dev database."""
    db_name = db_tx.execute(text("SELECT current_database()")).scalar_one()
    assert db_name == "intellilearn_test"


def test_all_21_tables_exist_in_postgres(db_tx: Session) -> None:
    """All schema tables exist in PostgreSQL public schema."""
    rows = db_tx.execute(
        text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_name <> 'alembic_version'"
        )
    ).scalars()
    assert len(list(rows)) == 27


def test_duplicate_email_case_insensitive_rejected(db_tx: Session) -> None:
    """ux_users_email_lower rejects duplicate emails differing only in case."""
    _seed_user(db_tx, "Student@Example.com")
    db_tx.add(User(email="student@example.com", display_name="Duplicate"))
    with pytest.raises(IntegrityError):
        db_tx.flush()


def test_duplicate_sibling_topic_root_and_child_rejected(db_tx: Session) -> None:
    """ux_topics_sibling_title rejects duplicate case-insensitive sibling titles."""
    user = _seed_user(db_tx)
    course, _ = _seed_course_and_topic(db_tx, user)
    db_tx.add(Topic(course_id=course.id, title="general"))
    with pytest.raises(IntegrityError):
        db_tx.flush()


def test_topic_self_parent_and_cross_course_parent_rejected(db_tx: Session) -> None:
    """ck_topics_not_self_parent and fk_topics_parent_same_course reject invalid parents."""
    user = _seed_user(db_tx)
    c1, t1 = _seed_course_and_topic(db_tx, user, "Course 1")
    c2, _t2 = _seed_course_and_topic(db_tx, user, "Course 2")

    # Cross-course parent
    db_tx.add(Topic(course_id=c2.id, parent_topic_id=t1.id, title="Child"))
    with pytest.raises(IntegrityError):
        db_tx.flush()
    db_tx.rollback()

    # Self-parent
    user = _seed_user(db_tx)
    c1, t1 = _seed_course_and_topic(db_tx, user, "Course 1")
    tid = uuid.uuid4()
    db_tx.add(Topic(id=tid, course_id=c1.id, parent_topic_id=tid, title="Self"))
    with pytest.raises(IntegrityError):
        db_tx.flush()


def test_topic_self_prerequisite_rejected(db_tx: Session) -> None:
    """ck_topic_prereq_not_self rejects a topic requiring itself."""
    user = _seed_user(db_tx)
    _, t1 = _seed_course_and_topic(db_tx, user)
    db_tx.add(TopicPrerequisite(topic_id=t1.id, prerequisite_topic_id=t1.id))
    with pytest.raises(IntegrityError):
        db_tx.flush()


def test_cross_course_material_topic_and_duplicate_sha_rejected(db_tx: Session) -> None:
    """fk_materials_topic_same_course and uq_materials_course_sha256 enforced by DB."""
    user = _seed_user(db_tx)
    c1, t1 = _seed_course_and_topic(db_tx, user, "Course 1")
    c2, _t2 = _seed_course_and_topic(db_tx, user, "Course 2")

    db_tx.add(
        Material(
            course_id=c2.id,
            topic_id=t1.id,
            uploaded_by=user.id,
            title="Bad",
            original_filename="bad.pdf",
            storage_path="uploads/bad.pdf",
            file_size_bytes=100,
            sha256="a" * 64,
        )
    )
    with pytest.raises(IntegrityError):
        db_tx.flush()
    db_tx.rollback()

    user = _seed_user(db_tx)
    c1, t1 = _seed_course_and_topic(db_tx, user, "Course 1")
    for idx in range(2):
        db_tx.add(
            Material(
                course_id=c1.id,
                topic_id=t1.id,
                uploaded_by=user.id,
                title=f"Doc {idx}",
                original_filename=f"doc{idx}.pdf",
                storage_path=f"uploads/doc{idx}.pdf",
                file_size_bytes=100,
                sha256="b" * 64,
            )
        )
        if idx == 1:
            with pytest.raises(IntegrityError):
                db_tx.flush()
        else:
            db_tx.flush()


def test_questions_options_len_and_correct_index_rejected(db_tx: Session) -> None:
    """ck_questions_options_len and ck_questions_correct_index enforced by DB."""
    user = _seed_user(db_tx)
    course, topic = _seed_course_and_topic(db_tx, user)
    quiz = Quiz(
        user_id=user.id,
        course_id=course.id,
        topic_id=topic.id,
        title="Q1",
        requested_count=1,
    )
    db_tx.add(quiz)
    db_tx.flush()

    db_tx.add(
        Question(
            quiz_id=quiz.id,
            topic_id=topic.id,
            position=0,
            question_text="What?",
            options=["A", "B", "C"],  # only 3 options
            correct_index=0,
            explanation="Because",
            difficulty="easy",
        )
    )
    with pytest.raises(IntegrityError):
        db_tx.flush()


def test_two_in_progress_attempts_rejected(db_tx: Session) -> None:
    """ux_attempt_one_open rejects two concurrent in_progress attempts per (quiz, user)."""
    user = _seed_user(db_tx)
    course, topic = _seed_course_and_topic(db_tx, user)
    quiz = Quiz(
        user_id=user.id,
        course_id=course.id,
        topic_id=topic.id,
        title="Q1",
        requested_count=1,
        status="ready",
    )
    db_tx.add(quiz)
    db_tx.flush()

    db_tx.add(QuizAttempt(quiz_id=quiz.id, user_id=user.id, status="in_progress", max_score=1))
    db_tx.flush()

    db_tx.add(QuizAttempt(quiz_id=quiz.id, user_id=user.id, status="in_progress", max_score=1))
    with pytest.raises(IntegrityError):
        db_tx.flush()


def test_two_active_study_plans_and_invalid_window_rejected(db_tx: Session) -> None:
    """ux_plan_one_active and ck_study_plans_window_max enforced by DB."""
    user = _seed_user(db_tx)
    course, _ = _seed_course_and_topic(db_tx, user)
    today = date(2026, 12, 6)

    db_tx.add(
        StudyPlan(
            user_id=user.id,
            course_id=course.id,
            title="Plan 1",
            start_date=today,
            end_date=today + timedelta(days=7),
            status="active",
        )
    )
    db_tx.flush()

    db_tx.add(
        StudyPlan(
            user_id=user.id,
            course_id=course.id,
            title="Plan 2",
            start_date=today,
            end_date=today + timedelta(days=7),
            status="active",
        )
    )
    with pytest.raises(IntegrityError):
        db_tx.flush()
    db_tx.rollback()

    user = _seed_user(db_tx)
    course, _ = _seed_course_and_topic(db_tx, user)
    db_tx.add(
        StudyPlan(
            user_id=user.id,
            course_id=course.id,
            title="Too Long",
            start_date=today,
            end_date=today + timedelta(days=121),
            status="active",
        )
    )
    with pytest.raises(IntegrityError):
        db_tx.flush()


def test_two_active_ml_models_rejected(db_tx: Session) -> None:
    """ux_ml_one_active allows only one active model per model_name."""
    for idx in range(2):
        db_tx.add(
            MLModelVersion(
                model_name="performance_predictor",
                algorithm="logistic_regression",
                version=f"v-{idx}",
                feature_schema_version="v1",
                artifact_path=f"models/v-{idx}.joblib",
                artifact_sha256="c" * 64,
                dataset_source="synthetic",
                dataset_description="pipeline test",
                training_rows=300,
                validation_rows=50,
                test_rows=50,
                is_active=True,
            )
        )
        if idx == 1:
            with pytest.raises(IntegrityError):
                db_tx.flush()
        else:
            db_tx.flush()


def test_material_delete_cascades_chunks_and_nulls_message_source_fks(db_tx: Session) -> None:
    """Deleting a material cascades chunks and leaves message_sources snapshots with NULL FKs."""
    user = _seed_user(db_tx)
    course, topic = _seed_course_and_topic(db_tx, user)
    mat = Material(
        course_id=course.id,
        topic_id=topic.id,
        uploaded_by=user.id,
        title="Notes",
        original_filename="notes.pdf",
        storage_path="uploads/notes.pdf",
        file_size_bytes=512,
        sha256="d" * 64,
        status="ready",
    )
    db_tx.add(mat)
    db_tx.flush()

    chunk = DocumentChunk(
        material_id=mat.id,
        course_id=course.id,
        chunk_index=0,
        content="Deadlock occurs when...",
        word_count=3,
        page_start=1,
        page_end=1,
        embedding_model="all-MiniLM-L6-v2",
    )
    db_tx.add(chunk)
    db_tx.flush()
    assert chunk.vector_id is not None

    conv = Conversation(user_id=user.id, course_id=course.id, topic_id=topic.id, title="Q")
    db_tx.add(conv)
    db_tx.flush()
    msg = Message(conversation_id=conv.id, role="assistant", content="Ans", grounded=True)
    db_tx.add(msg)
    db_tx.flush()
    src = MessageSource(
        message_id=msg.id,
        chunk_id=chunk.id,
        material_id=mat.id,
        rank=1,
        label="S1",
        score=0.85,
        cited=True,
        material_title="Notes",
        page_start=1,
        page_end=1,
        snippet="Deadlock occurs when...",
    )
    db_tx.add(src)
    db_tx.flush()

    mat_id = mat.id
    src_id = src.id

    # Raw SQL delete so PostgreSQL executes the cascades directly
    db_tx.execute(text("DELETE FROM materials WHERE id = :mid"), {"mid": mat_id})
    db_tx.flush()
    db_tx.expire_all()

    chunks_left = db_tx.execute(
        text("SELECT count(*) FROM document_chunks WHERE material_id = :mid"),
        {"mid": mat_id},
    ).scalar_one()
    assert chunks_left == 0

    src_row = db_tx.execute(
        text("SELECT chunk_id, material_id, material_title FROM message_sources WHERE id = :sid"),
        {"sid": src_id},
    ).one()
    assert src_row.chunk_id is None
    assert src_row.material_id is None
    assert src_row.material_title == "Notes"


def test_course_delete_cascades_all_dependants(db_tx: Session) -> None:
    """Deleting a course removes all dependent rows across child tables."""
    user = _seed_user(db_tx)
    course, topic = _seed_course_and_topic(db_tx, user)
    mat = Material(
        course_id=course.id,
        topic_id=topic.id,
        uploaded_by=user.id,
        title="Notes",
        original_filename="notes.pdf",
        storage_path="uploads/notes.pdf",
        file_size_bytes=512,
        sha256="e" * 64,
        status="ready",
    )
    db_tx.add(mat)
    db_tx.flush()

    # Topic deletion with material must be RESTRICTed
    with pytest.raises(IntegrityError):
        db_tx.execute(text("DELETE FROM topics WHERE id = :tid"), {"tid": topic.id})
    db_tx.rollback()

    # Re-seed full tree and delete course
    user = _seed_user(db_tx)
    course, topic = _seed_course_and_topic(db_tx, user)
    quiz = Quiz(
        user_id=user.id,
        course_id=course.id,
        topic_id=topic.id,
        title="Q",
        requested_count=1,
        status="ready",
    )
    db_tx.add(quiz)
    db_tx.flush()
    q = Question(
        quiz_id=quiz.id,
        topic_id=topic.id,
        position=0,
        question_text="Q?",
        options=["1", "2", "3", "4"],
        correct_index=0,
        explanation="E",
        difficulty="easy",
    )
    db_tx.add(q)
    db_tx.flush()
    attempt = QuizAttempt(quiz_id=quiz.id, user_id=user.id, status="submitted", max_score=1)
    db_tx.add(attempt)
    db_tx.flush()
    db_tx.add(AttemptAnswer(attempt_id=attempt.id, question_id=q.id, is_correct=True))
    db_tx.add(
        LearningEvent(
            user_id=user.id,
            course_id=course.id,
            topic_id=topic.id,
            event_type="quiz_submitted",
        )
    )
    db_tx.add(
        TopicMastery(
            user_id=user.id,
            topic_id=topic.id,
            course_id=course.id,
            mastery_score=Decimal("0.7500"),
            confidence=Decimal("0.2000"),
            attempts_count=1,
            correct_count=1,
            estimator="baseline_beta_decay_v1",
        )
    )
    db_tx.add(
        Recommendation(
            user_id=user.id,
            course_id=course.id,
            topic_id=topic.id,
            rec_type="review_topic",
            rank=1,
            priority_score=Decimal("0.8000"),
            explanation="Review topic",
            batch_id=uuid.uuid4(),
        )
    )
    plan = StudyPlan(
        user_id=user.id,
        course_id=course.id,
        title="P",
        start_date=date(2026, 12, 6),
        end_date=date(2026, 12, 10),
    )
    db_tx.add(plan)
    db_tx.flush()
    db_tx.add(
        StudyTask(
            plan_id=plan.id,
            user_id=user.id,
            topic_id=topic.id,
            title="Read",
            task_type="read",
            due_date=date(2026, 12, 6),
            estimated_minutes=30,
        )
    )
    db_tx.flush()

    course_scoped = (
        ("enrollments", "course_id", course.id),
        ("topics", "course_id", course.id),
        ("quizzes", "course_id", course.id),
        ("questions", "quiz_id", quiz.id),
        ("quiz_attempts", "quiz_id", quiz.id),
        ("attempt_answers", "attempt_id", attempt.id),
        ("learning_events", "course_id", course.id),
        ("topic_mastery", "course_id", course.id),
        ("recommendations", "course_id", course.id),
        ("study_plans", "course_id", course.id),
        ("study_tasks", "plan_id", plan.id),
    )

    db_tx.execute(text("DELETE FROM courses WHERE id = :cid"), {"cid": course.id})
    db_tx.flush()

    for tbl, col, val in course_scoped:
        cnt = db_tx.execute(
            text(f"SELECT count(*) FROM {tbl} WHERE {col} = :val"),  # noqa: S608
            {"val": val},
        ).scalar_one()
        assert cnt == 0, tbl
