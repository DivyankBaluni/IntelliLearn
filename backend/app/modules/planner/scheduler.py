"""Deterministic prerequisite- and mastery-aware study plan scheduler (T-405)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from app.core.enums import TaskType


@dataclass(frozen=True)
class TopicScheduleCandidate:
    """Topic input to the deterministic scheduler."""

    topic_id: uuid.UUID
    title: str
    mastery_score: float
    attempts_count: int
    has_ready_material: bool
    first_material_id: uuid.UUID | None
    prerequisite_ids: tuple[uuid.UUID, ...]
    priority: int = 2
    difficulty: str = "medium"


@dataclass(frozen=True)
class ScheduledTaskSpec:
    """One generated study task ready for DB persistence."""

    topic_id: uuid.UUID
    material_id: uuid.UUID | None
    title: str
    description: str
    task_type: TaskType
    due_date: date
    estimated_minutes: int
    position: int


def collect_study_days(
    *,
    start_date: date,
    end_date: date,
    study_weekdays: list[int],
) -> list[date]:
    """Return sorted study dates within [start_date, end_date] matching study_weekdays (0=Mon)."""
    allowed = {d for d in study_weekdays if 0 <= d <= 6}
    days: list[date] = []
    cursor = start_date
    while cursor <= end_date:
        if cursor.weekday() in allowed:
            days.append(cursor)
        cursor += timedelta(days=1)
    return days


_DIFFICULTY_RANK = {"easy": 1, "medium": 2, "hard": 3}
_DIFFICULTY_MIN_DELTA = {"easy": -5, "medium": 0, "hard": 10}


def build_schedule(
    candidates: list[TopicScheduleCandidate],
    *,
    study_days: list[date],
    daily_minutes: int,
    weak_threshold: float = 0.60,
    strong_threshold: float = 0.80,
    exam_date: date | None = None,
) -> list[ScheduledTaskSpec]:
    """Order topics (prerequisites first, priority & weakest first) and pack into study_days."""
    if not candidates or not study_days:
        return []

    by_id = {c.topic_id: c for c in candidates}
    ordered: list[TopicScheduleCandidate] = []
    visited: set[uuid.UUID] = set()

    # Sort base candidates by explicit priority (high first), unassessed/weakest mastery, difficulty
    sorted_base = sorted(
        candidates,
        key=lambda c: (
            -max(1, min(3, c.priority)),
            0 if c.attempts_count == 0 else 1,
            c.mastery_score,
            -_DIFFICULTY_RANK.get(c.difficulty, 2),
            c.title,
        ),
    )

    def visit(tid: uuid.UUID) -> None:
        if tid in visited or tid not in by_id:
            return
        visited.add(tid)
        cand = by_id[tid]
        for pid in cand.prerequisite_ids:
            visit(pid)
        ordered.append(cand)

    for cand in sorted_base:
        visit(cand.topic_id)

    task_templates: list[tuple[TopicScheduleCandidate, TaskType, int, str, str]] = []
    for cand in ordered:
        diff_delta = _DIFFICULTY_MIN_DELTA.get(cand.difficulty, 0)
        if cand.attempts_count == 0 or cand.mastery_score < weak_threshold:
            if cand.has_ready_material:
                read_mins = max(10, min(daily_minutes, 40 + diff_delta))
                task_templates.append(
                    (
                        cand,
                        TaskType.REVIEW if cand.attempts_count > 0 else TaskType.READ,
                        read_mins,
                        f"Study {cand.title}",
                        f"Review core concepts and examples in {cand.title} ({cand.difficulty}).",
                    )
                )
            quiz_mins = max(10, min(daily_minutes, 25 + diff_delta))
            task_templates.append(
                (
                    cand,
                    TaskType.QUIZ,
                    quiz_mins,
                    f"Practice Quiz: {cand.title}",
                    f"Complete a targeted quiz on {cand.title} to measure mastery.",
                )
            )
        elif cand.mastery_score < strong_threshold:
            quiz_mins = max(10, min(daily_minutes, 20 + diff_delta))
            task_templates.append(
                (
                    cand,
                    TaskType.QUIZ,
                    quiz_mins,
                    f"Reinforce {cand.title}",
                    f"Take a practice quiz on {cand.title} to reach strong mastery.",
                )
            )
        else:
            rev_mins = max(10, min(daily_minutes, 15 + max(0, diff_delta)))
            task_templates.append(
                (
                    cand,
                    TaskType.REVIEW,
                    rev_mins,
                    f"Quick Review: {cand.title}",
                    f"Spaced recap of key points in {cand.title}.",
                )
            )

    # Deduplicate templates by (topic_id, task_type, title)
    seen_templates: set[tuple[uuid.UUID, TaskType, str]] = set()
    unique_templates: list[tuple[TopicScheduleCandidate, TaskType, int, str, str]] = []
    for item in task_templates:
        key = (item[0].topic_id, item[1], item[3])
        if key not in seen_templates:
            seen_templates.add(key)
            unique_templates.append(item)

    active_days = study_days
    if exam_date is not None:
        pre_exam = [d for d in study_days if d <= exam_date]
        if pre_exam:
            active_days = pre_exam

    scheduled: list[ScheduledTaskSpec] = []
    day_used: dict[date, int] = dict.fromkeys(active_days, 0)
    day_pos: dict[date, int] = dict.fromkeys(active_days, 0)
    day_idx = 0

    for cand, t_type, est_mins, title, desc in unique_templates:
        # Spread chronologically across active_days with remaining budget,
        # or wrap round-robin if all days are full.
        placed = False
        for offset in range(len(active_days)):
            idx = (day_idx + offset) % len(active_days)
            d = active_days[idx]
            if day_used[d] + est_mins <= daily_minutes:
                day_used[d] += est_mins
                scheduled.append(
                    ScheduledTaskSpec(
                        topic_id=cand.topic_id,
                        material_id=cand.first_material_id,
                        title=title,
                        description=desc,
                        task_type=t_type,
                        due_date=d,
                        estimated_minutes=est_mins,
                        position=day_pos[d],
                    )
                )
                day_pos[d] += 1
                day_idx = (idx + 1) % len(active_days)
                placed = True
                break
        if not placed:
            d = active_days[day_idx % len(active_days)]
            day_used[d] += est_mins
            scheduled.append(
                ScheduledTaskSpec(
                    topic_id=cand.topic_id,
                    material_id=cand.first_material_id,
                    title=title,
                    description=desc,
                    task_type=t_type,
                    due_date=d,
                    estimated_minutes=est_mins,
                    position=day_pos[d],
                )
            )
            day_pos[d] += 1
            day_idx = (day_idx + 1) % len(active_days)

    if exam_date is not None and active_days:
        rev_day = active_days[-1]
        existing_rev_topics = {
            s.topic_id
            for s in scheduled
            if s.due_date == rev_day and s.task_type == TaskType.REVIEW
        }
        for cand in ordered:
            if (
                cand.priority >= 2
                and cand.topic_id not in existing_rev_topics
                and (cand.attempts_count == 0 or cand.mastery_score < strong_threshold)
            ):
                scheduled.append(
                    ScheduledTaskSpec(
                        topic_id=cand.topic_id,
                        material_id=cand.first_material_id,
                        title=f"Pre-exam Revision: {cand.title}",
                        description=f"Final revision for {cand.title} before exam on {exam_date}.",
                        task_type=TaskType.REVIEW,
                        due_date=rev_day,
                        estimated_minutes=max(15, min(daily_minutes, 20)),
                        position=day_pos[rev_day],
                    )
                )
                day_pos[rev_day] += 1
                existing_rev_topics.add(cand.topic_id)

    return scheduled
