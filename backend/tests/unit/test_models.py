"""T-103 ORM metadata, enum, constraint, FK, index, and mapper validation tests."""

import warnings

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import configure_mappers

import app.modules  # noqa: F401
from app.core.db import Base
from app.core.enums import (
    AttemptStatus,
    CourseStatus,
    DatasetSource,
    EnrollmentRole,
    EnrollmentStatus,
    Estimator,
    EventType,
    MaterialErrorCode,
    MaterialStatus,
    MessageMode,
    MessageRole,
    MessageStatus,
    PlanMethod,
    PlanStatus,
    PredictionPurpose,
    ProcessingStage,
    QuestionDifficulty,
    QuizDifficulty,
    QuizErrorCode,
    QuizStatus,
    RecStatus,
    RecType,
    TaskOrigin,
    TaskStatus,
    TaskType,
    UserRole,
)

EXPECTED_TABLES = {
    "users",
    "user_llm_keys",
    "refresh_tokens",
    "auth_tokens",
    "courses",
    "enrollments",
    "topics",
    "topic_prerequisites",
    "materials",
    "document_chunks",
    "conversations",
    "messages",
    "message_sources",
    "quizzes",
    "questions",
    "quiz_attempts",
    "attempt_answers",
    "learning_events",
    "topic_mastery",
    "recommendations",
    "study_plans",
    "study_tasks",
    "user_planner_preferences",
    "user_availability_rules",
    "user_availability_exceptions",
    "global_study_sessions",
    "ml_model_versions",
    "ml_predictions",
}


def test_all_21_tables_registered_in_metadata() -> None:
    """All 21 documented tables must be registered on Base.metadata with no extras."""
    assert set(Base.metadata.tables.keys()) == EXPECTED_TABLES


def test_mappers_configure_without_warnings() -> None:
    """SQLAlchemy mappers must configure without errors or SAWarnings."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        configure_mappers()
    sa_warnings = [w for w in caught if "SAWarning" in w.category.__name__]
    assert sa_warnings == [], [str(w.message) for w in sa_warnings]


def test_primary_keys_match_spec() -> None:
    """UUID PK 'id' on standard tables; composite/user PKs on join/preference tables."""
    for name in EXPECTED_TABLES - {"topic_prerequisites", "user_planner_preferences"}:
        table = Base.metadata.tables[name]
        pk_cols = list(table.primary_key.columns)
        assert [c.name for c in pk_cols] == ["id"], name
        assert isinstance(pk_cols[0].type, PG_UUID), name

    pref = Base.metadata.tables["user_planner_preferences"]
    assert [c.name for c in pref.primary_key.columns] == ["user_id"]

    prereq = Base.metadata.tables["topic_prerequisites"]
    assert [c.name for c in prereq.primary_key.columns] == [
        "topic_id",
        "prerequisite_topic_id",
    ]


def test_critical_constraints_and_indexes_present() -> None:
    """Verify unique constraints, check constraints, composite FKs, and indexes."""
    tables = Base.metadata.tables

    assert "ux_users_email_lower" in {idx.name for idx in tables["users"].indexes}
    assert "uq_courses_owner_title" in {
        c.name for c in tables["courses"].constraints if isinstance(c, UniqueConstraint)
    }
    assert "uq_enrollments_user_course" in {
        c.name for c in tables["enrollments"].constraints if isinstance(c, UniqueConstraint)
    }

    topics_idx = {idx.name for idx in tables["topics"].indexes}
    assert {"ux_topics_sibling_title", "ix_topics_course", "ix_topics_parent"} <= topics_idx
    assert "uq_topics_id_course" in {
        c.name for c in tables["topics"].constraints if isinstance(c, UniqueConstraint)
    }
    assert any(
        fk.referred_table.name == "topics" and fk.column_keys == ["parent_topic_id", "course_id"]
        for fk in tables["topics"].foreign_key_constraints
    )

    materials_fks = tables["materials"].foreign_key_constraints
    assert any(
        fk.referred_table.name == "topics" and fk.column_keys == ["topic_id", "course_id"]
        for fk in materials_fks
    )
    assert "uq_materials_course_sha256" in {
        c.name for c in tables["materials"].constraints if isinstance(c, UniqueConstraint)
    }

    assert tables["document_chunks"].c.vector_id.identity is not None
    assert tables["document_chunks"].c.vector_id.identity.always is True

    questions_cks = {
        c.name for c in tables["questions"].constraints if isinstance(c, CheckConstraint)
    }
    assert {"ck_questions_options_len", "ck_questions_correct_index"} <= questions_cks

    assert "ux_attempt_one_open" in {idx.name for idx in tables["quiz_attempts"].indexes}
    assert "ux_plan_one_active" in {idx.name for idx in tables["study_plans"].indexes}
    assert "ux_ml_one_active" in {idx.name for idx in tables["ml_model_versions"].indexes}


def test_enums_have_expected_values() -> None:
    """Core enums match docs/03_DATABASE.md §4."""
    assert set(UserRole) == {"student", "instructor", "admin"}
    assert set(EnrollmentRole) == {"owner", "student"}
    assert set(EnrollmentStatus) == {"active", "dropped"}
    assert set(CourseStatus) == {"active", "archived"}
    assert set(MaterialStatus) == {"uploaded", "processing", "ready", "failed", "deleting"}
    assert set(ProcessingStage) == {
        "extracting",
        "chunking",
        "classifying",
        "embedding",
        "indexing",
    }
    assert len(MaterialErrorCode) == 8
    assert set(MessageRole) == {"user", "assistant"}
    assert set(MessageMode) == {"qa", "summarize", "explain"}
    assert set(MessageStatus) == {"completed", "failed"}
    assert set(QuizDifficulty) == {"easy", "medium", "hard", "mixed"}
    assert set(QuestionDifficulty) == {"easy", "medium", "hard"}
    assert set(QuizStatus) == {"generating", "ready", "failed"}
    assert len(QuizErrorCode) == 5
    assert set(AttemptStatus) == {"in_progress", "submitted"}
    assert len(EventType) == 12
    assert set(RecType) == {"assess_topic", "review_topic", "study_material", "practice_quiz"}
    assert set(RecStatus) == {"active", "dismissed", "completed", "superseded"}
    assert set(PlanStatus) == {"active", "completed", "archived"}
    assert set(PlanMethod) == {"rule_based", "llm_assisted"}
    assert set(TaskType) == {"read", "review", "quiz"}
    assert set(TaskStatus) == {"pending", "in_progress", "completed", "skipped"}
    assert set(TaskOrigin) == {"generated", "manual"}
    assert set(Estimator) == {"baseline_beta_decay_v1", "ml_model"}
    assert set(DatasetSource) == {"real_app_data", "public_dataset", "synthetic", "mixed"}
    assert set(PredictionPurpose) == {"mastery_probe", "question_outcome"}
