"""Domain modules package; importing registers all 21 ORM models on Base.metadata."""

from app.modules.analytics.models import LearningEvent, TopicMastery
from app.modules.courses.models import Course, Enrollment
from app.modules.materials.models import DocumentChunk, Material
from app.modules.ml_registry.models import MLModelVersion, MLPrediction
from app.modules.planner.models import (
    GlobalStudySession,
    StudyPlan,
    StudyTask,
    UserAvailabilityException,
    UserAvailabilityRule,
    UserPlannerPreference,
)
from app.modules.quizzes.models import AttemptAnswer, Question, Quiz, QuizAttempt
from app.modules.recommendations.models import Recommendation
from app.modules.study_partner.models import Conversation, Message, MessageSource
from app.modules.topics.models import Topic, TopicPrerequisite
from app.modules.users.models import AuthToken, RefreshToken, User

__all__ = [
    "AttemptAnswer",
    "AuthToken",
    "Conversation",
    "Course",
    "DocumentChunk",
    "Enrollment",
    "GlobalStudySession",
    "LearningEvent",
    "MLModelVersion",
    "MLPrediction",
    "Material",
    "Message",
    "MessageSource",
    "Question",
    "Quiz",
    "QuizAttempt",
    "Recommendation",
    "RefreshToken",
    "StudyPlan",
    "StudyTask",
    "Topic",
    "TopicMastery",
    "TopicPrerequisite",
    "User",
    "UserAvailabilityException",
    "UserAvailabilityRule",
    "UserPlannerPreference",
]
