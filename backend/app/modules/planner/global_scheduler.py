"""Global cross-subject timetable scheduler with hybrid availability (Stage 4)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, time, timedelta

from app.core.enums import GlobalSessionType


def _to_minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def _from_minutes(m: int) -> time:
    h, mm = divmod(m, 60)
    return time(hour=h, minute=mm)


def _merge_intervals(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not intervals:
        return []
    ordered = sorted(intervals)
    merged: list[tuple[int, int]] = [ordered[0]]
    for start, end in ordered[1:]:
        prev_s, prev_e = merged[-1]
        if start <= prev_e:
            merged[-1] = (prev_s, max(prev_e, end))
        else:
            merged.append((start, end))
    return merged


def _subtract_intervals(
    base: list[tuple[int, int]], blocked: list[tuple[int, int]]
) -> list[tuple[int, int]]:
    result = list(base)
    for b_start, b_end in blocked:
        next_res: list[tuple[int, int]] = []
        for a_start, a_end in result:
            if b_end <= a_start or b_start >= a_end:
                next_res.append((a_start, a_end))
            else:
                if a_start < b_start:
                    next_res.append((a_start, b_start))
                if b_end < a_end:
                    next_res.append((b_end, a_end))
        result = next_res
    return result


@dataclass(frozen=True)
class WeeklyRuleSpec:
    weekday: int
    start_time: time
    end_time: time


@dataclass(frozen=True)
class ExceptionSpec:
    exception_date: date
    kind: str  # free_block | busy_block | unavailable_day
    start_time: time | None
    end_time: time | None


@dataclass(frozen=True)
class OccupiedSlotSpec:
    session_date: date
    start_time: time
    end_time: time


@dataclass(frozen=True)
class PlannerPreferencesSpec:
    preferred_session_minutes: int = 45
    min_session_minutes: int = 20
    max_session_minutes: int = 90
    break_minutes: int = 10
    daily_max_minutes: int = 180


@dataclass(frozen=True)
class GlobalTopicCandidate:
    course_id: uuid.UUID
    course_title: str
    exam_date: date | None
    topic_id: uuid.UUID
    topic_title: str
    complexity: str
    importance_score: float
    estimated_minutes: int
    mastery_score: float
    attempts_count: int
    prerequisite_ids: tuple[uuid.UUID, ...]
    completed_minutes: int = 0


@dataclass(frozen=True)
class PlannedGlobalSession:
    course_id: uuid.UUID
    topic_id: uuid.UUID
    session_date: date
    start_time: time
    end_time: time
    duration_minutes: int
    session_type: GlobalSessionType
    title: str
    purpose: str


@dataclass(frozen=True)
class UnscheduledTopicNotice:
    course_id: uuid.UUID
    course_title: str
    topic_id: uuid.UUID
    topic_title: str
    remaining_minutes: int
    reason: str


@dataclass(frozen=True)
class GlobalScheduleResult:
    sessions: list[PlannedGlobalSession]
    unscheduled: list[UnscheduledTopicNotice]
    explanation: str


def compute_daily_available_slots(
    *,
    start_date: date,
    end_date: date,
    weekly_rules: list[WeeklyRuleSpec],
    exceptions: list[ExceptionSpec],
    occupied: list[OccupiedSlotSpec],
) -> dict[date, list[tuple[int, int]]]:
    """Compute free [start_min, end_min) intervals per date respecting rules & exceptions."""
    rules_by_day: dict[int, list[tuple[int, int]]] = {d: [] for d in range(7)}
    for r in weekly_rules:
        s, e = _to_minutes(r.start_time), _to_minutes(r.end_time)
        if e > s:
            rules_by_day[r.weekday].append((s, e))

    exc_by_date: dict[date, list[ExceptionSpec]] = {}
    for ex in exceptions:
        exc_by_date.setdefault(ex.exception_date, []).append(ex)

    occ_by_date: dict[date, list[tuple[int, int]]] = {}
    for oc in occupied:
        s, e = _to_minutes(oc.start_time), _to_minutes(oc.end_time)
        if e > s:
            occ_by_date.setdefault(oc.session_date, []).append((s, e))

    slots: dict[date, list[tuple[int, int]]] = {}
    cursor = start_date
    while cursor <= end_date:
        day_excs = exc_by_date.get(cursor, [])
        if any(ex.kind == "unavailable_day" for ex in day_excs):
            slots[cursor] = []
            cursor += timedelta(days=1)
            continue

        base = list(rules_by_day.get(cursor.weekday(), []))
        for ex in day_excs:
            if ex.kind == "free_block" and ex.start_time and ex.end_time:
                s, en = _to_minutes(ex.start_time), _to_minutes(ex.end_time)
                if en > s:
                    base.append((s, en))
        merged = _merge_intervals(base)

        blocked: list[tuple[int, int]] = []
        for ex in day_excs:
            if ex.kind == "busy_block" and ex.start_time and ex.end_time:
                s, en = _to_minutes(ex.start_time), _to_minutes(ex.end_time)
                if en > s:
                    blocked.append((s, en))
        blocked.extend(occ_by_date.get(cursor, []))
        if blocked:
            merged = _subtract_intervals(merged, _merge_intervals(blocked))

        slots[cursor] = merged
        cursor += timedelta(days=1)
    return slots


def _order_course_topics(cands: list[GlobalTopicCandidate]) -> list[GlobalTopicCandidate]:
    by_id = {c.topic_id: c for c in cands}
    ordered: list[GlobalTopicCandidate] = []
    visited: set[uuid.UUID] = set()
    comp_rank = {"low": 0, "medium": 1, "high": 2}
    base_sorted = sorted(
        cands,
        key=lambda c: (
            -c.importance_score,
            c.mastery_score if c.attempts_count > 0 else 0.35,
            comp_rank.get(c.complexity, 1),
            c.topic_title,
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

    for c in base_sorted:
        visit(c.topic_id)
    return ordered


def build_global_schedule(
    candidates: list[GlobalTopicCandidate],
    *,
    start_date: date,
    end_date: date,
    weekly_rules: list[WeeklyRuleSpec],
    exceptions: list[ExceptionSpec],
    occupied: list[OccupiedSlotSpec],
    prefs: PlannerPreferencesSpec,
) -> GlobalScheduleResult:
    """Schedule all selected subjects into one unified non-overlapping timetable."""
    daily_slots = compute_daily_available_slots(
        start_date=start_date,
        end_date=end_date,
        weekly_rules=weekly_rules,
        exceptions=exceptions,
        occupied=occupied,
    )

    # Group and topologically order topics per course
    by_course: dict[uuid.UUID, list[GlobalTopicCandidate]] = {}
    for c in candidates:
        by_course.setdefault(c.course_id, []).append(c)

    course_queues: list[tuple[tuple[int, date, str], list[GlobalTopicCandidate]]] = []
    for cid, c_list in by_course.items():
        _ = cid
        ordered = _order_course_topics(c_list)
        exam_d = ordered[0].exam_date
        sort_key = (0 if exam_d is not None else 1, exam_d or end_date, ordered[0].course_title)
        course_queues.append((sort_key, ordered))
    course_queues.sort(key=lambda item: item[0])

    # Interleave topics round-robin across courses (urgent courses first)
    interleaved: list[GlobalTopicCandidate] = []
    queues = [q for _, q in course_queues]
    while any(queues):
        for q in queues:
            if q:
                interleaved.append(q.pop(0))

    # Build session blocks per topic
    @dataclass
    class _Need:
        cand: GlobalTopicCandidate
        remaining_minutes: int
        session_type: GlobalSessionType
        purpose: str

    needs: list[_Need] = []
    for c in interleaved:
        near_exam = c.exam_date is not None and 0 <= (c.exam_date - start_date).days <= 7
        is_mastered = c.attempts_count > 0 and c.mastery_score >= 0.85
        if c.completed_minutes > 0:
            raw_rem = max(0, c.estimated_minutes - c.completed_minutes)
            if raw_rem < prefs.min_session_minutes:
                if (c.attempts_count > 0 and c.mastery_score < 0.70) or (near_exam and is_mastered):
                    rem_mins = prefs.min_session_minutes
                else:
                    continue
            else:
                rem_mins = raw_rem
        elif is_mastered and not near_exam:
            continue
        else:
            rem_mins = max(prefs.min_session_minutes, c.estimated_minutes)

        if c.attempts_count == 0:
            s_type = GlobalSessionType.LEARNING
            purpose = f"Learn core concepts in {c.topic_title} ({c.complexity} complexity)"
        elif c.mastery_score < 0.60:
            s_type = GlobalSessionType.REVISION
            purpose = f"Revise {c.topic_title} (current mastery {round(c.mastery_score * 100)}%)"
        else:
            s_type = GlobalSessionType.PRACTICE
            purpose = f"Practice {c.topic_title} to strengthen exam readiness"
        needs.append(
            _Need(
                cand=c,
                remaining_minutes=rem_mins,
                session_type=s_type,
                purpose=purpose,
            )
        )

    # Track already-used minutes per date from occupied slots
    used_minutes_by_date: dict[date, int] = {}
    for oc in occupied:
        dur = max(0, _to_minutes(oc.end_time) - _to_minutes(oc.start_time))
        used_minutes_by_date[oc.session_date] = used_minutes_by_date.get(oc.session_date, 0) + dur

    sessions: list[PlannedGlobalSession] = []
    unscheduled: list[UnscheduledTopicNotice] = []
    sorted_dates = sorted(daily_slots.keys())
    prereq_finish: dict[uuid.UUID, tuple[date, int]] = {}
    blocked_unscheduled: set[uuid.UUID] = set()

    # Mutable interval list per date
    free_map: dict[date, list[tuple[int, int]]] = {d: list(daily_slots[d]) for d in sorted_dates}

    for need in needs:
        c = need.cand
        deadline = min(end_date, c.exam_date) if c.exam_date is not None else end_date
        if deadline < start_date:
            unscheduled.append(
                UnscheduledTopicNotice(
                    course_id=c.course_id,
                    course_title=c.course_title,
                    topic_id=c.topic_id,
                    topic_title=c.topic_title,
                    remaining_minutes=need.remaining_minutes,
                    reason=f"Exam date ({c.exam_date}) is in the past.",
                )
            )
            blocked_unscheduled.add(c.topic_id)
            continue

        if any(pid in blocked_unscheduled for pid in c.prerequisite_ids):
            unscheduled.append(
                UnscheduledTopicNotice(
                    course_id=c.course_id,
                    course_title=c.course_title,
                    topic_id=c.topic_id,
                    topic_title=c.topic_title,
                    remaining_minutes=need.remaining_minutes,
                    reason=(
                        "Waiting on a prerequisite topic that could not fit "
                        f"before {deadline.isoformat()}."
                    ),
                )
            )
            blocked_unscheduled.add(c.topic_id)
            continue

        earliest_slot: tuple[date, int] | None = None
        for pid in c.prerequisite_ids:
            p_end = prereq_finish.get(pid)
            if p_end is not None and (earliest_slot is None or p_end > earliest_slot):
                earliest_slot = p_end

        part = 1
        last_finish: tuple[date, int] | None = None
        while need.remaining_minutes >= prefs.min_session_minutes:
            placed = False
            for d in sorted_dates:
                if d > deadline:
                    break
                if earliest_slot is not None and d < earliest_slot[0]:
                    continue
                daily_used = used_minutes_by_date.get(d, 0)
                daily_rem = prefs.daily_max_minutes - daily_used
                if daily_rem < prefs.min_session_minutes:
                    continue
                day_intervals = free_map[d]
                for idx, (iv_start, iv_end) in enumerate(day_intervals):
                    eff_start = iv_start
                    if earliest_slot is not None and d == earliest_slot[0]:
                        eff_start = max(iv_start, earliest_slot[1])
                    avail = iv_end - eff_start
                    if avail < prefs.min_session_minutes:
                        continue
                    target = min(
                        need.remaining_minutes,
                        prefs.preferred_session_minutes,
                        prefs.max_session_minutes,
                        daily_rem,
                        avail,
                    )
                    if target < prefs.min_session_minutes:
                        continue
                    s_end = eff_start + target
                    sessions.append(
                        PlannedGlobalSession(
                            course_id=c.course_id,
                            topic_id=c.topic_id,
                            session_date=d,
                            start_time=_from_minutes(eff_start),
                            end_time=_from_minutes(s_end),
                            duration_minutes=target,
                            session_type=(
                                GlobalSessionType.PRACTICE
                                if part > 1 and need.session_type == GlobalSessionType.LEARNING
                                else need.session_type
                            ),
                            title=f"{c.course_title}: {c.topic_title}",
                            purpose=need.purpose,
                        )
                    )
                    # Split interval cleanly if started mid-interval for prerequisite ordering
                    updated_intervals: list[tuple[int, int]] = []
                    if eff_start > iv_start:
                        updated_intervals.append((iv_start, eff_start))
                    next_start = s_end + prefs.break_minutes
                    if next_start < iv_end:
                        updated_intervals.append((next_start, iv_end))
                    day_intervals[idx : idx + 1] = updated_intervals
                    used_minutes_by_date[d] = daily_used + target
                    need.remaining_minutes -= target
                    last_finish = (d, s_end)
                    part += 1
                    placed = True
                    break
                if placed:
                    break
            if not placed:
                break

        if last_finish is not None:
            prereq_finish[c.topic_id] = last_finish

        if need.remaining_minutes >= prefs.min_session_minutes:
            unscheduled.append(
                UnscheduledTopicNotice(
                    course_id=c.course_id,
                    course_title=c.course_title,
                    topic_id=c.topic_id,
                    topic_title=c.topic_title,
                    remaining_minutes=need.remaining_minutes,
                    reason=(f"Insufficient available study time before {deadline.isoformat()}."),
                )
            )
            if last_finish is None:
                blocked_unscheduled.add(c.topic_id)

    sessions.sort(key=lambda s: (s.session_date, s.start_time))
    if not sessions and not unscheduled:
        explanation = (
            "All active topics already have completed or mastered study coverage "
            "for this planning window."
        )
    elif unscheduled:
        explanation = (
            f"Scheduled {len(sessions)} session(s). "
            f"{len(unscheduled)} topic(s) could not fully fit within your configured availability "
            "before their deadline — consider adding availability or adjusting priorities."
        )
    else:
        explanation = (
            f"Scheduled {len(sessions)} non-overlapping session(s) across your availability."
        )
    return GlobalScheduleResult(
        sessions=sessions,
        unscheduled=unscheduled,
        explanation=explanation,
    )
