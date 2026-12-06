"""Deterministic recency-weighted Beta posterior mastery estimator (docs/06 §3)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True)
class TopicAnswerSample:
    """Single graded answer for a topic used by the baseline mastery estimator."""

    is_correct: bool
    answered_at: datetime


@dataclass(frozen=True)
class BaselineMasteryEstimate:
    """Computed mastery, confidence, and raw counts for one topic."""

    mastery_score: float
    confidence: float
    attempts_count: int
    correct_count: int
    last_attempt_at: datetime | None


def estimate_baseline_mastery(
    samples: Sequence[TopicAnswerSample],
    *,
    as_of: datetime | None = None,
    half_life_days: float = 14.0,
    prior_alpha: float = 1.0,
    prior_beta: float = 1.0,
    min_attempts_confident: int = 5,
) -> BaselineMasteryEstimate:
    """Compute decayed Beta posterior mean and confidence for one topic."""
    ref_time = _ensure_utc(as_of or datetime.now(UTC))
    weighted_correct = 0.0
    weighted_total = 0.0
    correct_count = 0
    last_attempt_at: datetime | None = None

    for sample in samples:
        ts = _ensure_utc(sample.answered_at)
        if last_attempt_at is None or ts > last_attempt_at:
            last_attempt_at = ts
        age_days = max(0.0, (ref_time - ts).total_seconds() / 86400.0)
        weight = 0.5 ** (age_days / half_life_days)
        weighted_total += weight
        if sample.is_correct:
            weighted_correct += weight
            correct_count += 1

    n = len(samples)
    mastery = (prior_alpha + weighted_correct) / (prior_alpha + prior_beta + weighted_total)
    mastery = max(0.0, min(1.0, mastery))
    confidence = n / (n + min_attempts_confident) if n > 0 else 0.0

    return BaselineMasteryEstimate(
        mastery_score=round(mastery, 4),
        confidence=round(confidence, 4),
        attempts_count=n,
        correct_count=correct_count,
        last_attempt_at=last_attempt_at,
    )


def classify_mastery_status(
    *,
    attempts_count: int,
    mastery_score: float,
    weak_threshold: float = 0.60,
    strong_threshold: float = 0.80,
) -> str:
    """Classify topic mastery into weak | developing | strong | unassessed."""
    if attempts_count == 0:
        return "unassessed"
    if mastery_score < weak_threshold:
        return "weak"
    if mastery_score >= strong_threshold:
        return "strong"
    return "developing"


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)
