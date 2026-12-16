"""Integration tests for REC-1..3, PLN-1..9, and ML-1..2 (T-404, T-405)."""

import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.enums import MaterialStatus
from app.modules.courses.models import Course
from app.modules.materials.models import Material
from app.modules.topics.models import Topic
from app.modules.users.models import User


def test_recommendations_planner_and_ml_registry_lifecycle(
    client: TestClient,
    db_session: Session,
) -> None:
    me = client.get("/api/v1/users/me")
    assert me.status_code == 200
    user = db_session.get(User, uuid.UUID(me.json()["id"]))
    assert user is not None

    course = Course(owner_id=user.id, title=f"Planner Course {uuid.uuid4()}")
    db_session.add(course)
    db_session.flush()

    t1 = Topic(course_id=course.id, title="Processes", position=0, is_default=True)
    t2 = Topic(course_id=course.id, title="Deadlocks", position=1, is_default=False)
    db_session.add_all([t1, t2])
    db_session.flush()

    mat = Material(
        course_id=course.id,
        topic_id=t1.id,
        uploaded_by=user.id,
        title="proc_pdf",
        original_filename="proc.pdf",
        storage_path=f"uploads/{uuid.uuid4()}.pdf",
        file_size_bytes=512,
        sha256=uuid.uuid4().hex + uuid.uuid4().hex,
        status=MaterialStatus.READY.value,
        chunk_count=2,
    )
    db_session.add(mat)
    db_session.commit()

    headers = {"X-IntelliLearn-Client": "web"}

    # REC-2: refresh recommendations
    rec_refresh = client.post(
        f"/api/v1/courses/{course.id}/recommendations/refresh",
        headers=headers,
    )
    assert rec_refresh.status_code == 201
    recs = rec_refresh.json()["items"]
    assert len(recs) == 2
    assert recs[0]["rank"] == 1

    # REC-1: list active
    rec_list = client.get(f"/api/v1/courses/{course.id}/recommendations?status=active")
    assert rec_list.status_code == 200
    assert len(rec_list.json()["items"]) == 2

    # REC-3: dismiss first recommendation, then 409 on second update
    rec_id = recs[0]["id"]
    rec_patch = client.patch(
        f"/api/v1/recommendations/{rec_id}",
        json={"status": "dismissed"},
        headers=headers,
    )
    assert rec_patch.status_code == 200
    assert rec_patch.json()["status"] == "dismissed"

    rec_again = client.patch(
        f"/api/v1/recommendations/{rec_id}",
        json={"status": "completed"},
        headers=headers,
    )
    assert rec_again.status_code == 409
    assert rec_again.json()["error"]["code"] == "recommendation_not_active"

    # PLN-1: generate study plan
    today = date(2026, 12, 7)  # Monday
    end = today + timedelta(days=10)
    plan_resp = client.post(
        f"/api/v1/courses/{course.id}/study-plans",
        json={
            "start_date": today.isoformat(),
            "end_date": end.isoformat(),
            "daily_minutes": 60,
            "study_weekdays": [0, 1, 2, 3, 4],
            "today": today.isoformat(),
        },
        headers=headers,
    )
    assert plan_resp.status_code == 201
    plan = plan_resp.json()
    plan_id = plan["id"]
    assert len(plan["tasks"]) >= 2

    # Duplicate active plan -> 409 active_plan_exists
    dup_plan = client.post(
        f"/api/v1/courses/{course.id}/study-plans",
        json={
            "start_date": today.isoformat(),
            "end_date": end.isoformat(),
            "daily_minutes": 60,
            "study_weekdays": [0, 1, 2, 3, 4],
            "today": today.isoformat(),
        },
        headers=headers,
    )
    assert dup_plan.status_code == 409
    assert dup_plan.json()["error"]["code"] == "active_plan_exists"

    # PLN-8: complete first task
    first_task_id = plan["tasks"][0]["id"]
    task_done = client.patch(
        f"/api/v1/study-tasks/{first_task_id}",
        json={"status": "completed"},
        headers=headers,
    )
    assert task_done.status_code == 200
    assert task_done.json()["status"] == "completed"

    # PLN-6: adjust plan -> completed task remains completed
    adj_resp = client.post(
        f"/api/v1/study-plans/{plan_id}/adjust",
        json={"today": (today + timedelta(days=1)).isoformat()},
        headers=headers,
    )
    assert adj_resp.status_code == 200
    adj_tasks = adj_resp.json()["tasks"]
    assert any(t["id"] == first_task_id and t["status"] == "completed" for t in adj_tasks)

    # PLN-7 & PLN-9: add manual task then delete it
    manual_resp = client.post(
        f"/api/v1/study-plans/{plan_id}/tasks",
        json={
            "topic_id": str(t2.id),
            "title": "Extra deadlock reading",
            "task_type": "read",
            "due_date": today.isoformat(),
            "estimated_minutes": 20,
        },
        headers=headers,
    )
    assert manual_resp.status_code == 201
    manual_id = manual_resp.json()["id"]
    assert client.delete(f"/api/v1/study-tasks/{manual_id}", headers=headers).status_code == 204

    # PLN-2, PLN-3, PLN-4, PLN-5
    assert client.get(f"/api/v1/courses/{course.id}/study-plans").json()["total"] == 1
    assert client.get(f"/api/v1/study-plans/{plan_id}").json()["progress"]["completed"] == 1
    upd_plan = client.patch(
        f"/api/v1/study-plans/{plan_id}",
        json={"status": "completed"},
        headers=headers,
    )
    assert upd_plan.status_code == 200
    assert client.delete(f"/api/v1/study-plans/{plan_id}", headers=headers).status_code == 204

    # ML-1 & ML-2
    ml_list = client.get("/api/v1/ml/models")
    assert ml_list.status_code == 200
    ml_active = client.get("/api/v1/ml/models/active")
    assert ml_active.status_code == 200
    assert ml_active.json()["fallback_estimator"] == "baseline_beta_decay_v1"

    db_session.delete(course)
    db_session.commit()


def test_study_plan_priorities_difficulties_and_exam_date(
    client: TestClient,
    db_session: Session,
) -> None:
    headers = {"X-IntelliLearn-Client": "web"}
    c_resp = client.post(
        "/api/v1/courses",
        json={"title": f"PlanPrio-{uuid.uuid4()}"},
        headers=headers,
    )
    assert c_resp.status_code == 201
    course_id = uuid.UUID(c_resp.json()["id"])

    try:
        t1_resp = client.post(
            f"/api/v1/courses/{course_id}/topics",
            json={"title": "Low Priority Topic"},
            headers=headers,
        )
        t2_resp = client.post(
            f"/api/v1/courses/{course_id}/topics",
            json={"title": "High Priority Hard Topic"},
            headers=headers,
        )
        t1_id = t1_resp.json()["id"]
        t2_id = t2_resp.json()["id"]

        today = datetime.now(UTC).date()
        exam = today + timedelta(days=5)
        bad_exam = client.post(
            f"/api/v1/courses/{course_id}/study-plans",
            json={
                "start_date": today.isoformat(),
                "end_date": (today + timedelta(days=10)).isoformat(),
                "exam_date": (today - timedelta(days=1)).isoformat(),
                "daily_minutes": 60,
                "study_weekdays": [0, 1, 2, 3, 4, 5, 6],
                "today": today.isoformat(),
            },
            headers=headers,
        )
        assert bad_exam.status_code == 422

        # Exam date on today when today's weekday is excluded -> 422 no_study_days
        other_weekdays = [d for d in range(7) if d != today.weekday()]
        no_days_exam = client.post(
            f"/api/v1/courses/{course_id}/study-plans",
            json={
                "start_date": today.isoformat(),
                "end_date": (today + timedelta(days=10)).isoformat(),
                "exam_date": today.isoformat(),
                "daily_minutes": 60,
                "study_weekdays": other_weekdays,
                "today": today.isoformat(),
            },
            headers=headers,
        )
        assert no_days_exam.status_code == 422
        assert no_days_exam.json()["error"]["code"] == "no_study_days"

        ok_plan = client.post(
            f"/api/v1/courses/{course_id}/study-plans",
            json={
                "start_date": today.isoformat(),
                "end_date": (today + timedelta(days=10)).isoformat(),
                "exam_date": exam.isoformat(),
                "daily_minutes": 60,
                "study_weekdays": [0, 1, 2, 3, 4, 5, 6],
                "topic_ids": [t1_id, t2_id],
                "topic_priorities": {t1_id: 1, t2_id: 3},
                "topic_difficulties": {t1_id: "easy", t2_id: "hard"},
                "today": today.isoformat(),
            },
            headers=headers,
        )
        assert ok_plan.status_code == 201
        data = ok_plan.json()
        assert data["params"]["exam_date"] == exam.isoformat()
        assert data["tasks"][0]["topic_id"] == t2_id
        assert any(
            "Pre-exam Revision: High Priority Hard Topic" in t["title"] for t in data["tasks"]
        )
        assert all(t["due_date"] <= exam.isoformat() for t in data["tasks"])
    finally:
        client.delete(f"/api/v1/courses/{course_id}", headers=headers)
