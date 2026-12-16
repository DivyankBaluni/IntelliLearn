"""Integration tests for QZ-1..8 and AN-1..5 (T-302, T-303)."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import MaterialStatus
from app.modules.courses.models import Course
from app.modules.materials.models import DocumentChunk, Material
from app.modules.quizzes import service as quiz_service
from app.modules.topics.models import Topic
from app.modules.users.models import User


def _seed_course_with_ready_material(
    db: Session,
    user: User,
) -> tuple[Course, Topic, Material]:
    course = Course(owner_id=user.id, title=f"Quiz Integration {uuid.uuid4()}")
    db.add(course)
    db.flush()

    topic = Topic(course_id=course.id, title="Processes", position=0, is_default=True)
    db.add(topic)
    db.flush()

    mat = Material(
        course_id=course.id,
        topic_id=topic.id,
        uploaded_by=user.id,
        title="proc_notes",
        original_filename="proc_notes.pdf",
        storage_path=f"uploads/{uuid.uuid4()}.pdf",
        file_size_bytes=512,
        sha256=uuid.uuid4().hex + uuid.uuid4().hex,
        status=MaterialStatus.READY.value,
        chunk_count=1,
    )
    db.add(mat)
    db.flush()

    chunk = DocumentChunk(
        material_id=mat.id,
        course_id=course.id,
        chunk_index=0,
        content="A process is an executing program with its own address space and PCB.",
        word_count=12,
        page_start=3,
        page_end=3,
        embedding_model="fake-minilm-384",
    )
    db.add(chunk)
    db.commit()
    return course, topic, mat


def test_quiz_lifecycle_answer_hiding_grading_and_analytics(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    me = client.get("/api/v1/users/me")
    assert me.status_code == 200
    user = db_session.get(User, uuid.UUID(me.json()["id"]))
    assert user is not None
    course, topic, _ = _seed_course_with_ready_material(db_session, user)

    headers = {"X-IntelliLearn-Client": "web"}

    # QZ-1: generate quiz (FakeLLMProvider runs in background task under TestClient)
    resp = client.post(
        f"/api/v1/courses/{course.id}/quizzes",
        json={"num_questions": 3, "difficulty": "mixed", "topic_id": str(topic.id)},
        headers=headers,
    )
    assert resp.status_code == 202
    quiz_id = resp.json()["id"]

    # Ensure background task runs cleanly even if TestClient defers or ran it
    quiz_service.run_quiz_generation(uuid.UUID(quiz_id), test_settings)

    # QZ-2: list quizzes
    list_resp = client.get(f"/api/v1/courses/{course.id}/quizzes")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    # QZ-3: get quiz without answer keys
    detail_resp = client.get(f"/api/v1/quizzes/{quiz_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["status"] == "ready"
    assert len(detail["questions"]) == 3
    for q in detail["questions"]:
        assert "correct_index" not in q
        assert "explanation" not in q

    # QZ-5: start attempt
    att_resp = client.post(f"/api/v1/quizzes/{quiz_id}/attempts", headers=headers)
    assert att_resp.status_code == 201
    attempt_id = att_resp.json()["id"]
    assert att_resp.json()["max_score"] == 3

    # Duplicate open attempt -> 409 attempt_in_progress
    dup_resp = client.post(f"/api/v1/quizzes/{quiz_id}/attempts", headers=headers)
    assert dup_resp.status_code == 409
    assert dup_resp.json()["error"]["code"] == "attempt_in_progress"

    # QZ-7 while in_progress -> no answers revealed
    inprog_resp = client.get(f"/api/v1/attempts/{attempt_id}")
    assert inprog_resp.status_code == 200
    assert inprog_resp.json()["status"] == "in_progress"
    assert "results" not in inprog_resp.json()

    # QZ-8 invalid question id -> 422 invalid_answers
    bad_sub = client.post(
        f"/api/v1/attempts/{attempt_id}/submit",
        json={"answers": [{"question_id": str(uuid.uuid4()), "selected_index": 0}]},
        headers=headers,
    )
    assert bad_sub.status_code == 422
    assert bad_sub.json()["error"]["code"] == "invalid_answers"

    # QZ-8 valid submission (answer 2 questions, skip 1)
    answers_payload = [
        {"question_id": detail["questions"][0]["id"], "selected_index": 0, "time_taken_seconds": 5},
        {"question_id": detail["questions"][1]["id"], "selected_index": 1, "time_taken_seconds": 7},
    ]
    sub_resp = client.post(
        f"/api/v1/attempts/{attempt_id}/submit",
        json={"answers": answers_payload},
        headers=headers,
    )
    assert sub_resp.status_code == 200
    result = sub_resp.json()
    assert result["status"] == "submitted"
    assert result["max_score"] == 3
    assert len(result["results"]) == 3
    assert len(result["mastery_update"]) == 1
    assert result["mastery_update"][0]["estimator"] == "baseline_beta_decay_v1"

    # Re-submit -> 409 attempt_already_submitted
    resub_resp = client.post(
        f"/api/v1/attempts/{attempt_id}/submit",
        json={"answers": answers_payload},
        headers=headers,
    )
    assert resub_resp.status_code == 409
    assert resub_resp.json()["error"]["code"] == "attempt_already_submitted"

    # AN-1..5: analytics endpoints reflect submitted attempt
    ov_resp = client.get(f"/api/v1/courses/{course.id}/analytics/overview")
    assert ov_resp.status_code == 200
    assert ov_resp.json()["attempts_total"] == 1
    assert ov_resp.json()["questions_answered"] == 3

    topics_resp = client.get(f"/api/v1/courses/{course.id}/analytics/topics")
    assert topics_resp.status_code == 200
    assert len(topics_resp.json()) == 1
    assert topics_resp.json()[0]["attempts_count"] == 3

    hist_resp = client.get(f"/api/v1/courses/{course.id}/analytics/history")
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()["points"]) == 1

    act_resp = client.get(f"/api/v1/courses/{course.id}/analytics/activity")
    assert act_resp.status_code == 200
    assert len(act_resp.json()["days"]) >= 1

    recomp_resp = client.post(f"/api/v1/courses/{course.id}/analytics/recompute", headers=headers)
    assert recomp_resp.status_code == 200
    assert recomp_resp.json()["recomputed"] == 1

    # QZ-6 & QZ-4
    att_list = client.get(f"/api/v1/quizzes/{quiz_id}/attempts")
    assert att_list.status_code == 200
    assert att_list.json()["total"] == 1

    del_resp = client.delete(f"/api/v1/quizzes/{quiz_id}", headers=headers)
    assert del_resp.status_code == 204
    db_session.delete(course)
    db_session.commit()


def test_run_quiz_generation_uses_test_database_url_in_test_mode(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
    monkeypatch,
) -> None:
    """Verify run_quiz_generation uses test_database_url only in test mode."""
    from app.core.enums import QuizStatus
    from app.modules.quizzes.models import Quiz
    from app.modules.quizzes.schemas import QuizCreate

    me = client.get("/api/v1/users/me")
    assert me.status_code == 200
    user = db_session.get(User, uuid.UUID(me.json()["id"]))
    assert user is not None
    course, topic, _ = _seed_course_with_ready_material(db_session, user)

    mismatched_cfg = test_settings.model_copy(
        update={
            "environment": "test",
            "database_url": "postgresql+psycopg://testuser:pass@localhost:5432/non_test_db",
            "test_database_url": test_settings.test_database_url,
            "llm_provider": "fake",
        }
    )

    try:
        quiz = quiz_service.create_quiz_job(
            db_session,
            user,
            course.id,
            QuizCreate(num_questions=2, topic_id=topic.id),
            mismatched_cfg,
        )
        # Must use test_database_url rather than database_url in test mode
        quiz_service.run_quiz_generation(quiz.id, mismatched_cfg)
        db_session.expire_all()
        updated = db_session.get(Quiz, quiz.id)
        assert updated is not None
        assert updated.status == QuizStatus.READY.value

        # Non-test mode delegates to get_session_factory() (settings.database_url)
        called: list[str] = []
        prod_cfg = test_settings.model_copy(update={"environment": "development"})

        def _fake_factory():
            called.append("get_session_factory")
            return lambda: db_session

        monkeypatch.setattr(quiz_service, "get_session_factory", _fake_factory)
        monkeypatch.setattr(
            quiz_service,
            "_run_quiz_generation_with_factory",
            lambda _qid, _cfg, _factory: called.append("ran"),
        )
        quiz_service.run_quiz_generation(quiz.id, prod_cfg)
        assert called == ["get_session_factory", "ran"]
    finally:
        db_session.delete(course)
        db_session.commit()


def test_analytics_overview_excludes_default_general_when_only_failed_material_uses_it(
    client, db_session
):
    from app.core.enums import MaterialStatus
    from app.modules.materials.models import Material

    me = client.get("/api/v1/users/me")
    assert me.status_code == 200
    user = db_session.get(User, uuid.UUID(me.json()["id"]))
    assert user is not None

    hdrs = {"X-IntelliLearn-Client": "web"}
    c_res = client.post(
        "/api/v1/courses",
        json={"title": "Analytics Empty General Test"},
        headers=hdrs,
    )
    assert c_res.status_code == 201
    course_id = uuid.UUID(c_res.json()["id"])

    try:
        topics = client.get(f"/api/v1/courses/{course_id}/topics?tree=false").json()["items"]
        general_topic = next(
            t for t in topics if t["is_default"] and t["title"].lower() == "general"
        )

        t_res = client.post(
            f"/api/v1/courses/{course_id}/topics",
            json={"title": "CPU Scheduling"},
            headers=hdrs,
        )
        assert t_res.status_code == 201

        failed_mat = Material(
            course_id=course_id,
            topic_id=uuid.UUID(general_topic["id"]),
            uploaded_by=user.id,
            title="failed_scan",
            original_filename="failed_scan.pdf",
            storage_path="data/uploads/failed_scan.pdf",
            file_size_bytes=200,
            sha256="b" * 64,
            status=MaterialStatus.FAILED.value,
            error_message="No readable text found",
        )
        db_session.add(failed_mat)
        db_session.commit()

        topics_resp = client.get(f"/api/v1/courses/{course_id}/analytics/topics")
        assert topics_resp.status_code == 200
        titles = [item["title"] for item in topics_resp.json()]
        assert "CPU Scheduling" in titles
        assert "General" not in titles
    finally:
        course = db_session.get(Course, course_id)
        if course is not None:
            db_session.delete(course)
            db_session.commit()
