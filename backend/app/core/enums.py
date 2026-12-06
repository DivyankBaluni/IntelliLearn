"""Authoritative string enums mirrored from docs/03_DATABASE.md §4."""

from enum import StrEnum


class UserRole(StrEnum):
    STUDENT = "student"
    INSTRUCTOR = "instructor"
    ADMIN = "admin"


class EnrollmentRole(StrEnum):
    OWNER = "owner"
    STUDENT = "student"


class EnrollmentStatus(StrEnum):
    ACTIVE = "active"
    DROPPED = "dropped"


class CourseStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class MaterialStatus(StrEnum):
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"
    DELETING = "deleting"


class ProcessingStage(StrEnum):
    EXTRACTING = "extracting"
    CHUNKING = "chunking"
    EMBEDDING = "embedding"
    INDEXING = "indexing"


class MaterialErrorCode(StrEnum):
    NO_EXTRACTABLE_TEXT = "no_extractable_text"
    PDF_ENCRYPTED = "pdf_encrypted"
    PDF_CORRUPT = "pdf_corrupt"
    PDF_TOO_MANY_PAGES = "pdf_too_many_pages"
    EXTRACTION_TIMEOUT = "extraction_timeout"
    EMBEDDING_UNAVAILABLE = "embedding_unavailable"
    INDEX_WRITE_FAILED = "index_write_failed"
    INTERNAL_ERROR = "internal_error"


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class MessageMode(StrEnum):
    QA = "qa"
    SUMMARIZE = "summarize"
    EXPLAIN = "explain"


class MessageStatus(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"


class QuizDifficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
    MIXED = "mixed"


class QuestionDifficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class QuizStatus(StrEnum):
    GENERATING = "generating"
    READY = "ready"
    FAILED = "failed"


class QuizErrorCode(StrEnum):
    NO_READY_MATERIAL = "no_ready_material"
    LLM_INVALID_OUTPUT = "llm_invalid_output"
    LLM_UNAVAILABLE = "llm_unavailable"
    INSUFFICIENT_VALID_QUESTIONS = "insufficient_valid_questions"
    INTERNAL_ERROR = "internal_error"


class AttemptStatus(StrEnum):
    IN_PROGRESS = "in_progress"
    SUBMITTED = "submitted"


class EventType(StrEnum):
    MATERIAL_UPLOADED = "material_uploaded"
    MATERIAL_VIEWED = "material_viewed"
    QUESTION_ASKED = "question_asked"
    QUIZ_GENERATED = "quiz_generated"
    QUIZ_STARTED = "quiz_started"
    QUIZ_SUBMITTED = "quiz_submitted"
    RECOMMENDATION_REFRESHED = "recommendation_refreshed"
    RECOMMENDATION_STATUS_CHANGED = "recommendation_status_changed"
    STUDY_PLAN_CREATED = "study_plan_created"
    STUDY_PLAN_ADJUSTED = "study_plan_adjusted"
    STUDY_TASK_COMPLETED = "study_task_completed"
    STUDY_TASK_SKIPPED = "study_task_skipped"


class RecType(StrEnum):
    ASSESS_TOPIC = "assess_topic"
    REVIEW_TOPIC = "review_topic"
    STUDY_MATERIAL = "study_material"
    PRACTICE_QUIZ = "practice_quiz"


class RecStatus(StrEnum):
    ACTIVE = "active"
    DISMISSED = "dismissed"
    COMPLETED = "completed"
    SUPERSEDED = "superseded"


class PlanStatus(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class PlanMethod(StrEnum):
    RULE_BASED = "rule_based"
    LLM_ASSISTED = "llm_assisted"


class TaskType(StrEnum):
    READ = "read"
    REVIEW = "review"
    QUIZ = "quiz"


class TaskStatus(StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    SKIPPED = "skipped"


class TaskOrigin(StrEnum):
    GENERATED = "generated"
    MANUAL = "manual"


class Estimator(StrEnum):
    BASELINE_BETA_DECAY_V1 = "baseline_beta_decay_v1"
    ML_MODEL = "ml_model"


class DatasetSource(StrEnum):
    REAL_APP_DATA = "real_app_data"
    PUBLIC_DATASET = "public_dataset"
    SYNTHETIC = "synthetic"
    MIXED = "mixed"


class PredictionPurpose(StrEnum):
    MASTERY_PROBE = "mastery_probe"
    QUESTION_OUTCOME = "question_outcome"


def enum_values(enum_cls: type[StrEnum]) -> tuple[str, ...]:
    """Return tuple of string values for SQL CHECK constraints."""
    return tuple(member.value for member in enum_cls)
