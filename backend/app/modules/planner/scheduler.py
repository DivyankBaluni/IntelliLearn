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


def build_schedule(
    candidates: list[TopicScheduleCandidate],
    *,
    study_days: list[date],
    daily_minutes: int,
    weak_threshold: float = 0.60,
    strong_threshold: float = 0.80,
) -> list[ScheduledTaskSpec]:
    """Order topics (prerequisites first, weakest first) and pack tasks into study_days."""
    if not candidates or not study_days:
        return []

    by_id = {c.topic_id: c for c in candidates}
    ordered: list[TopicScheduleCandidate] = []
    visited: set[uuid.UUID] = set()

    # Sort base candidates by lowest mastery first, unassessed prioritized
    sorted_base = sorted(
        candidates,
        key=lambda c: (0 if c.attempts_count == 0 else 1, c.mastery_score, c.title),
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
        if cand.attempts_count == 0 or cand.mastery_score < weak_threshold:
            if cand.has_ready_material:
                read_mins = min(40, daily_minutes)
                task_templates.append(
                    (
                        cand,
                        TaskType.REVIEW if cand.attempts_count > 0 else TaskType.READ,
                        max(15, read_mins),
                        f"Study {cand.title}",
                        f"Review core concepts and examples in {cand.title}.",
                    )
                )
            quiz_mins = min(25, daily_minutes)
            task_templates.append(
                (
                    cand,
                    TaskType.QUIZ,
                    max(15, quiz_mins),
                    f"Practice Quiz: {cand.title}",
                    f"Complete a targeted quiz on {cand.title} to measure mastery.",
                )
            )
        elif cand.mastery_score < strong_threshold:
            quiz_mins = min(20, daily_minutes)
            task_templates.append(
                (
                    cand,
                    TaskType.QUIZ,
                    max(15, quiz_mins),
                    f"Reinforce {cand.title}",
                    f"Take a practice quiz on {cand.title} to reach strong mastery.",
                )
            )
        else:
            rev_mins = min(15, daily_minutes)
            task_templates.append(
                (
                    cand,
                    TaskType.REVIEW,
                    max(10, rev_mins),
                    f"Quick Review: {cand.title}",
                    f"Spaced recap of key points in {cand.title}.",
                )
            )

    scheduled: list[ScheduledTaskSpec] = []
    day_used: dict[date, int] = dict.fromkeys(study_days, 0)
    day_pos: dict[date, int] = dict.fromkeys(study_days, 0)
    day_idx = 0

    for cand, t_type, est_mins, title, desc in task_templates:
        # Advance to a day with remaining budget, or wrap round-robin if all days are full
        placed = False
        for offset in range(len(study_days)):
            idx = (day_idx + offset) % len(study_days)
            d = study_days[idx]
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
                day_idx = idx
                placed = True
                break
        if not placed:
            d = study_days[day_idx % len(study_days)]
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
            day_idx = (day_idx + 1) % len(study_days)

    return scheduled
