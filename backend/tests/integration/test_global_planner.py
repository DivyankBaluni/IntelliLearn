"""Stage 4 tests: hybrid availability, global multi-subject timetable, and Adjust from today."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.main import create_app
from app.modules.topics.models import Topic

_WEB_HEADERS = {"X-IntelliLearn-Client": "web"}


def test_global_planner_multi_subject_availability_exceptions_and_adjust(
    test_settings: Settings, db_tx: Session
) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db] = lambda: db_tx

    today = datetime.now(UTC).date()
    end_d = today + timedelta(days=10)

    with TestClient(app, base_url="http://127.0.0.1") as client:
        # Create Course 1 (OS) with exam in 6 days
        os_cid = client.post(
            "/api/v1/courses",
            json={
                "title": f"Operating Systems {uuid.uuid4()}",
                "target_date": (today + timedelta(days=6)).isoformat(),
            },
            headers=_WEB_HEADERS,
        ).json()["id"]
        t_os1 = Topic(
            course_id=uuid.UUID(os_cid),
            title="Processes",
            complexity="low",
            estimated_minutes=45,
        )
        t_os2 = Topic(
            course_id=uuid.UUID(os_cid),
            title="Deadlocks",
            complexity="high",
            estimated_minutes=45,
        )
        db_tx.add_all([t_os1, t_os2])
        db_tx.flush()

        # Prerequisite: Processes must be studied before Deadlocks
        pr_res = client.put(
            f"/api/v1/topics/{t_os2.id}/prerequisites",
            json={"prerequisite_topic_ids": [str(t_os1.id)]},
            headers=_WEB_HEADERS,
        )
        assert pr_res.status_code == 200

        # 1. Generating without configured availability -> 422
        client.put("/api/v1/availability/weekly", json={"rules": []}, headers=_WEB_HEADERS)
        no_avail = client.post(
            "/api/v1/global-planner/generate",
            json={"start_date": today.isoformat(), "end_date": end_d.isoformat()},
            headers=_WEB_HEADERS,
        )
        assert no_avail.status_code == 422
        assert no_avail.json()["error"]["code"] == "availability_not_configured"

        # 2. Configure weekly availability (every weekday 18:00-20:00) + preferences
        pref = client.put(
            "/api/v1/availability/preferences",
            json={
                "preferred_session_minutes": 45,
                "min_session_minutes": 20,
                "max_session_minutes": 60,
                "break_minutes": 10,
                "daily_max_minutes": 90,
            },
            headers=_WEB_HEADERS,
        )
        assert pref.status_code == 200

        rules = [{"weekday": d, "start_time": "18:00:00", "end_time": "20:00:00"} for d in range(7)]
        r_res = client.put(
            "/api/v1/availability/weekly",
            json={"rules": rules},
            headers=_WEB_HEADERS,
        )
        assert r_res.status_code == 200

        # Add an unavailable_day exception for tomorrow
        unavail_date = today + timedelta(days=1)
        exc_res = client.post(
            "/api/v1/availability/exceptions",
            json={
                "exception_date": unavail_date.isoformat(),
                "kind": "unavailable_day",
                "reason": "Family event",
            },
            headers=_WEB_HEADERS,
        )
        assert exc_res.status_code == 201

        # 3. Generate timetable for OS
        gen1 = client.post(
            "/api/v1/global-planner/generate",
            json={"start_date": today.isoformat(), "end_date": end_d.isoformat()},
            headers=_WEB_HEADERS,
        )
        assert gen1.status_code == 200
        sessions1 = gen1.json()["sessions"]
        assert len(sessions1) >= 2
        # Processes (prereq) must be placed at or before Deadlocks chronologically
        proc_sessions = [s for s in sessions1 if s["topic_id"] == str(t_os1.id)]
        dead_sessions = [s for s in sessions1 if s["topic_id"] == str(t_os2.id)]
        assert proc_sessions
        assert dead_sessions
        assert (proc_sessions[-1]["session_date"], proc_sessions[-1]["end_time"]) <= (
            dead_sessions[0]["session_date"],
            dead_sessions[0]["start_time"],
        )
        # Never scheduled on unavailable_date or after OS exam
        for s in sessions1:
            assert s["session_date"] != unavail_date.isoformat()
            assert s["session_date"] <= (today + timedelta(days=6)).isoformat()

        # Complete the first session (Processes, 45m) and mark a future session skipped
        first_sid = proc_sessions[0]["id"]
        done = client.patch(
            f"/api/v1/global-planner/sessions/{first_sid}",
            json={"status": "completed"},
            headers=_WEB_HEADERS,
        )
        assert done.status_code == 200
        assert done.json()["status"] == "completed"

        skip_sid = dead_sessions[0]["id"]
        skipped_res = client.patch(
            f"/api/v1/global-planner/sessions/{skip_sid}",
            json={"status": "skipped"},
            headers=_WEB_HEADERS,
        )
        assert skipped_res.status_code == 200

        # 4. Add second subject (Computer Networks) and Adjust from today (preview then apply)
        cn_cid = client.post(
            "/api/v1/courses",
            json={
                "title": f"Computer Networks {uuid.uuid4()}",
                "target_date": end_d.isoformat(),
            },
            headers=_WEB_HEADERS,
        ).json()["id"]
        t_cn = Topic(
            course_id=uuid.UUID(cn_cid),
            title="TCP Congestion Control",
            complexity="medium",
            estimated_minutes=60,
        )
        db_tx.add(t_cn)
        db_tx.flush()

        prev = client.post(
            "/api/v1/global-planner/adjust",
            json={"end_date": end_d.isoformat(), "preview": True},
            headers=_WEB_HEADERS,
        )
        assert prev.status_code == 200
        assert prev.json()["preview"] is True
        assert prev.json()["preserved_completed_count"] == 1

        applied = client.post(
            "/api/v1/global-planner/adjust",
            json={"end_date": end_d.isoformat(), "preview": False},
            headers=_WEB_HEADERS,
        )
        assert applied.status_code == 200
        assert applied.json()["preserved_completed_count"] == 1

        # Verify completed + skipped sessions are preserved and CN fits without overlaps
        all_sessions = client.get("/api/v1/global-planner/sessions").json()["items"]
        assert any(s["id"] == first_sid and s["status"] == "completed" for s in all_sessions)
        assert any(s["id"] == skip_sid and s["status"] == "skipped" for s in all_sessions)
        # Completed 45m topic (Processes) should not be re-scheduled for duplicate learning
        pending_proc = [
            s for s in all_sessions if s["topic_id"] == str(t_os1.id) and s["status"] == "pending"
        ]
        assert pending_proc == []
        assert any(s["course_id"] == cn_cid for s in all_sessions)

        # Far client start_date fails validation cleanly
        bad_tz = client.post(
            "/api/v1/global-planner/adjust",
            json={
                "start_date": (today + timedelta(days=5)).isoformat(),
                "end_date": end_d.isoformat(),
                "preview": True,
            },
            headers=_WEB_HEADERS,
        )
        assert bad_tz.status_code == 422

        by_day: dict[str, list[tuple[str, str]]] = {}
        for s in all_sessions:
            by_day.setdefault(s["session_date"], []).append((s["start_time"], s["end_time"]))
        for intervals in by_day.values():
            intervals.sort()
            for i in range(1, len(intervals)):
                assert intervals[i][0] >= intervals[i - 1][1]

        # 5. Impossible constraint test: 500-minute topic in 1 day -> unscheduled notice
        t_huge = Topic(
            course_id=uuid.UUID(cn_cid),
            title="Distributed Consensus Deep Dive",
            complexity="high",
            estimated_minutes=500,
        )
        db_tx.add(t_huge)
        db_tx.flush()
        tight = client.post(
            "/api/v1/global-planner/generate",
            json={
                "start_date": today.isoformat(),
                "end_date": today.isoformat(),
                "replace_future_generated": True,
            },
            headers=_WEB_HEADERS,
        )
        assert tight.status_code == 200
        assert len(tight.json()["unscheduled"]) >= 1
