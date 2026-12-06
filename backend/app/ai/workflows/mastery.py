"""MasteryWorkflow: gather attempts -> baseline estimate -> upsert topic_mastery (docs/06 §9.1)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import AttemptStatus, Estimator
from app.ml.baseline import TopicAnswerSample, estimate_baseline_mastery
from app.modules.analytics.models import TopicMastery
from app.modules.quizzes.models import AttemptAnswer, Question, QuizAttempt


@dataclass(frozen=True)
class TopicMasteryDelta:
    """Before/after mastery snapshot for one topic."""

    topic_id: uuid.UUID
    before: float
    after: float
    confidence: float
    estimator: str


class MasteryWorkflow:
    """Recomputes and upserts topic_mastery rows for a user's course topics."""

    def recompute_topics(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        topic_ids: list[uuid.UUID],
        settings: Settings,
        as_of: datetime | None = None,
    ) -> list[TopicMasteryDelta]:
        """Compute baseline mastery for each topic_id and upsert topic_mastery."""
        if not topic_ids:
            return []
        unique_topic_ids = list(dict.fromkeys(topic_ids))
        now = as_of or datetime.now(UTC)

        existing_rows = {
            row.topic_id: row
            for row in db.execute(
                select(TopicMastery).where(
                    TopicMastery.user_id == user_id,
                    TopicMastery.topic_id.in_(unique_topic_ids),
                )
            )
            .scalars()
            .all()
        }

        answer_rows = db.execute(
            select(Question.topic_id, AttemptAnswer.is_correct, AttemptAnswer.answered_at)
            .join(AttemptAnswer, AttemptAnswer.question_id == Question.id)
            .join(QuizAttempt, QuizAttempt.id == AttemptAnswer.attempt_id)
            .where(
                QuizAttempt.user_id == user_id,
                QuizAttempt.status == AttemptStatus.SUBMITTED.value,
                Question.topic_id.in_(unique_topic_ids),
            )
            .order_by(AttemptAnswer.answered_at.asc())
        ).all()

        samples_by_topic: dict[uuid.UUID, list[TopicAnswerSample]] = {
            tid: [] for tid in unique_topic_ids
        }
        for tid, is_correct, answered_at in answer_rows:
            samples_by_topic[tid].append(
                TopicAnswerSample(is_correct=bool(is_correct), answered_at=answered_at)
            )

        deltas: list[TopicMasteryDelta] = []
        prior_default = round(
            settings.mastery_prior_alpha
            / (settings.mastery_prior_alpha + settings.mastery_prior_beta),
            4,
        )

        for tid in unique_topic_ids:
            existing = existing_rows.get(tid)
            before_score = float(existing.mastery_score) if existing is not None else prior_default
            est = estimate_baseline_mastery(
                samples_by_topic[tid],
                as_of=now,
                half_life_days=settings.mastery_half_life_days,
                prior_alpha=settings.mastery_prior_alpha,
                prior_beta=settings.mastery_prior_beta,
                min_attempts_confident=settings.mastery_min_attempts_confident,
            )

            score_dec = Decimal(f"{est.mastery_score:.4f}")
            conf_dec = Decimal(f"{est.confidence:.4f}")

            if existing is None:
                db.add(
                    TopicMastery(
                        user_id=user_id,
                        topic_id=tid,
                        course_id=course_id,
                        mastery_score=score_dec,
                        confidence=conf_dec,
                        attempts_count=est.attempts_count,
                        correct_count=est.correct_count,
                        last_attempt_at=est.last_attempt_at,
                        estimator=Estimator.BASELINE_BETA_DECAY_V1.value,
                        model_version_id=None,
                        computed_at=now,
                    )
                )
            else:
                existing.mastery_score = score_dec
                existing.confidence = conf_dec
                existing.attempts_count = est.attempts_count
                existing.correct_count = est.correct_count
                existing.last_attempt_at = est.last_attempt_at
                existing.estimator = Estimator.BASELINE_BETA_DECAY_V1.value
                existing.model_version_id = None
                existing.computed_at = now

            deltas.append(
                TopicMasteryDelta(
                    topic_id=tid,
                    before=before_score,
                    after=est.mastery_score,
                    confidence=est.confidence,
                    estimator=Estimator.BASELINE_BETA_DECAY_V1.value,
                )
            )

        db.flush()
        return deltas
