"""Unit tests for baseline decayed Beta posterior mastery estimator (T-303)."""

from datetime import UTC, datetime, timedelta

from app.ml.baseline import TopicAnswerSample, classify_mastery_status, estimate_baseline_mastery


def test_baseline_cold_start() -> None:
    est = estimate_baseline_mastery([])
    assert est.mastery_score == 0.5
    assert est.confidence == 0.0
    assert est.attempts_count == 0
    assert est.correct_count == 0
    assert est.last_attempt_at is None
    assert (
        classify_mastery_status(attempts_count=0, mastery_score=est.mastery_score) == "unassessed"
    )


def test_baseline_recency_decay_and_confidence() -> None:
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    # 5 recent correct answers -> high mastery & confidence = 5/(5+5) = 0.5
    recent_samples = [
        TopicAnswerSample(is_correct=True, answered_at=now - timedelta(hours=i)) for i in range(5)
    ]
    est_recent = estimate_baseline_mastery(recent_samples, as_of=now)
    assert est_recent.attempts_count == 5
    assert est_recent.correct_count == 5
    assert est_recent.confidence == 0.5
    assert est_recent.mastery_score > 0.80
    assert (
        classify_mastery_status(
            attempts_count=est_recent.attempts_count,
            mastery_score=est_recent.mastery_score,
        )
        == "strong"
    )

    # An older incorrect answer (28 days ago = 2 half-lives -> weight 0.25) has less pull
    # than a recent incorrect answer (0 days ago -> weight 1.0)
    old_wrong = estimate_baseline_mastery(
        [
            TopicAnswerSample(is_correct=False, answered_at=now - timedelta(days=28)),
            TopicAnswerSample(is_correct=True, answered_at=now),
        ],
        as_of=now,
    )
    new_wrong = estimate_baseline_mastery(
        [
            TopicAnswerSample(is_correct=True, answered_at=now - timedelta(days=28)),
            TopicAnswerSample(is_correct=False, answered_at=now),
        ],
        as_of=now,
    )
    assert old_wrong.mastery_score > new_wrong.mastery_score
