"""Unit tests for planner scheduler chronological spread and deduplication."""

from __future__ import annotations

import uuid
from datetime import date, timedelta

from app.core.enums import TaskType
from app.modules.planner.scheduler import TopicScheduleCandidate, build_schedule


def test_build_schedule_spreads_chronologically_and_deduplicates() -> None:
    t1 = uuid.uuid4()
    t2 = uuid.uuid4()
    days = [date(2026, 12, 8) + timedelta(days=i) for i in range(7)]
    candidates = [
        TopicScheduleCandidate(
            topic_id=t1,
            title="Processes",
            mastery_score=0.35,
            attempts_count=1,
            has_ready_material=True,
            first_material_id=None,
            prerequisite_ids=(),
            priority=3,
            difficulty="medium",
        ),
        TopicScheduleCandidate(
            topic_id=t2,
            title="Memory",
            mastery_score=0.65,
            attempts_count=2,
            has_ready_material=True,
            first_material_id=None,
            prerequisite_ids=(),
            priority=2,
            difficulty="medium",
        ),
        # Duplicate candidate should not produce duplicate tasks
        TopicScheduleCandidate(
            topic_id=t2,
            title="Memory",
            mastery_score=0.65,
            attempts_count=2,
            has_ready_material=True,
            first_material_id=None,
            prerequisite_ids=(),
            priority=2,
            difficulty="medium",
        ),
    ]

    specs = build_schedule(
        candidates,
        study_days=days,
        daily_minutes=90,
        weak_threshold=0.5,
        strong_threshold=0.8,
        exam_date=days[-1],
    )

    # Tasks should spread across multiple days rather than packing onto days[0]
    due_dates = [s.due_date for s in specs if not s.title.startswith("Pre-exam")]
    assert len(set(due_dates)) >= 3
    assert due_dates[0] == days[0]

    # No duplicate (topic_id, task_type, title, due_date) entries
    keys = [(s.topic_id, s.task_type, s.title, s.due_date) for s in specs]
    assert len(keys) == len(set(keys))
    assert any(s.task_type == TaskType.REVIEW and s.due_date == days[-1] for s in specs)
