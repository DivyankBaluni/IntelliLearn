"""API tests for T-206: Study Partner SP-1..6, AC-SP-1..4, and error handling."""

import json
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.llm.base import LLMInvalidOutput, LLMTimeout
from app.ai.llm.providers.fake import FakeLLMProvider
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.enums import EventType, MaterialStatus, MessageRole, MessageStatus
from app.main import create_app
from app.modules.analytics.models import LearningEvent
from app.modules.courses.models import Course
from app.modules.materials.models import DocumentChunk, Material
from app.modules.study_partner.models import Message
from app.modules.study_partner.router import get_optional_llm_provider
from app.modules.topics.models import Topic
from app.modules.users.models import User
from app.rag.embedder import FakeEmbedder
from app.rag.runtime import get_vector_store

_WEB_HEADERS = {"X-IntelliLearn-Client": "web"}


def _seed_course_with_ready_material(
    db: Session,
    cfg: Settings,
    *,
    title: str = "OS",
) -> tuple[Course, Topic, Material]:
    user = db.execute(select(User).where(User.email == cfg.single_user_email)).scalar_one()
    course = Course(owner_id=user.id, title=f"{title}-{uuid.uuid4()}")
    db.add(course)
    db.flush()

    from app.core.enums import EnrollmentRole, EnrollmentStatus
    from app.modules.courses.models import Enrollment

    db.add(
        Enrollment(
            user_id=user.id,
            course_id=course.id,
            role=EnrollmentRole.OWNER.value,
            status=EnrollmentStatus.ACTIVE.value,
        )
    )
    topic = Topic(course_id=course.id, title="General", position=0, is_default=True)
    db.add(topic)
    db.flush()

    mat = Material(
        course_id=course.id,
        topic_id=topic.id,
        uploaded_by=user.id,
        title="Unit 3 notes",
        original_filename="unit3.pdf",
        storage_path=f"uploads/{user.id}/{course.id}/u3.pdf",
        file_size_bytes=2048,
        sha256=uuid.uuid4().hex + uuid.uuid4().hex,
        status=MaterialStatus.READY.value,
        page_count=5,
        chunk_count=1,
    )
    db.add(mat)
    db.flush()

    chunk = DocumentChunk(
        material_id=mat.id,
        course_id=course.id,
        chunk_index=0,
        content=(
            "The four necessary conditions for deadlock are mutual exclusion, "
            "hold and wait, no preemption, and circular wait."
        ),
        word_count=18,
        page_start=4,
        page_end=4,
        embedding_model="fake-minilm-384",
    )
    db.add(chunk)
    db.flush()

    embedder = FakeEmbedder(dim=cfg.embedding_dim)
    store = get_vector_store(cfg)
    store.add((user.id, course.id), [int(chunk.vector_id)], embedder.embed([chunk.content]))
    return course, topic, mat


def test_study_partner_crud_grounded_not_covered_general_and_errors(
    test_settings: Settings, db_tx: Session, tmp_path: Path
) -> None:
    cfg = test_settings.model_copy(
        update={"data_dir": tmp_path, "chat_history_turns": 2, "rate_limit_llm_per_minute": 100}
    )
    fake_llm = FakeLLMProvider()
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_db] = lambda: db_tx
    app.dependency_overrides[get_optional_llm_provider] = lambda: fake_llm

    with TestClient(app, base_url="http://127.0.0.1") as client:
        # Ensure user exists via SYS-2
        assert client.get("/api/v1/users/me").status_code == 200

        # Course with NO ready materials -> 409 no_ready_material
        empty_course = client.post(
            "/api/v1/courses", json={"title": f"Empty-{uuid.uuid4()}"}, headers=_WEB_HEADERS
        ).json()
        conv_empty = client.post(
            f"/api/v1/courses/{empty_course['id']}/conversations",
            json={},
            headers=_WEB_HEADERS,
        ).json()
        no_mat_res = client.post(
            f"/api/v1/conversations/{conv_empty['id']}/messages",
            json={"content": "Anything?"},
            headers=_WEB_HEADERS,
        )
        assert no_mat_res.status_code == 409
        assert no_mat_res.json()["error"]["code"] == "no_ready_material"

        # Seed course with ready material & vector
        course, _topic, mat = _seed_course_with_ready_material(db_tx, cfg)

        # SP-1: Create conversation
        c_res = client.post(
            f"/api/v1/courses/{course.id}/conversations",
            json={},
            headers=_WEB_HEADERS,
        )
        assert c_res.status_code == 201
        conv_id = c_res.json()["id"]

        # SP-6 (AC-SP-1, AC-SP-2): Grounded Q&A with sources
        fake_llm.script(
            [
                json.dumps(
                    {
                        "answer": (
                            "Deadlock requires mutual exclusion, hold and wait, "
                            "no preemption, and circular wait [S1]."
                        ),
                        "grounded": True,
                        "used_sources": ["S1"],
                    }
                )
            ]
        )
        ask1 = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"content": "What are the four necessary conditions for deadlock?"},
            headers=_WEB_HEADERS,
        )
        assert ask1.status_code == 201
        body1 = ask1.json()
        assert body1["assistant_message"]["grounded"] is True
        assert len(body1["assistant_message"]["sources"]) == 1
        src = body1["assistant_message"]["sources"][0]
        assert src["label"] == "S1"
        assert src["cited"] is True
        assert src["page_start"] == 4
        assert src["material_id"] == str(mat.id)
        assert len(fake_llm.calls) == 1

        # SP-6 (AC-SP-3): Not-covered question -> 0 LLM calls, grounded=False, sources=[]
        calls_before = len(fake_llm.calls)
        ask2 = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"content": "How do you bake a sourdough loaf?"},
            headers=_WEB_HEADERS,
        )
        assert ask2.status_code == 201
        assert len(fake_llm.calls) == calls_before  # Zero LLM calls
        body2 = ask2.json()
        assert body2["assistant_message"]["grounded"] is False
        assert body2["assistant_message"]["sources"] == []

        # SP-6: allow_general_knowledge=True -> LLM called, stored grounded=False
        fake_llm.script(
            [
                json.dumps(
                    {
                        "answer": (
                            "This answer is from general knowledge (not your materials): "
                            "mix flour, water, salt, and starter."
                        ),
                        "grounded": True,  # workflow forces grounded=False when no sources
                        "used_sources": [],
                    }
                )
            ]
        )
        ask3 = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={
                "content": "How do you bake a sourdough loaf?",
                "allow_general_knowledge": True,
            },
            headers=_WEB_HEADERS,
        )
        assert ask3.status_code == 201
        assert ask3.json()["assistant_message"]["grounded"] is False

        # SP-6: LLM invalid JSON -> bounded repair once -> 502 llm_invalid_output & user failed
        fake_llm.script(["{bad json", "{still bad json"])
        ask_bad = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"content": "Explain deadlock conditions again."},
            headers=_WEB_HEADERS,
        )
        assert ask_bad.status_code == 502
        assert ask_bad.json()["error"]["code"] == "llm_invalid_output"

        # SP-6: LLM timeout -> 502 llm_unavailable
        fake_llm.script([LLMTimeout("timeout")])
        ask_to = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"content": "What are the four necessary conditions for deadlock?"},
            headers=_WEB_HEADERS,
        )
        assert ask_to.status_code == 502
        assert ask_to.json()["error"]["code"] == "llm_unavailable"

        # SP-2: List conversations (auto-title from first question)
        convs = client.get(f"/api/v1/courses/{course.id}/conversations").json()
        assert convs["total"] == 1
        assert convs["items"][0]["title"].startswith("What are the four")

        # SP-3: Get conversation detail (messages oldest first)
        detail = client.get(f"/api/v1/conversations/{conv_id}").json()
        assert detail["messages"]["total"] >= 6
        failed_msgs = (
            db_tx.execute(
                select(Message).where(
                    Message.conversation_id == uuid.UUID(conv_id),
                    Message.role == MessageRole.USER.value,
                    Message.status == MessageStatus.FAILED.value,
                )
            )
            .scalars()
            .all()
        )
        assert len(failed_msgs) == 2

        # LearningEvent recorded for completed questions
        events_cnt = (
            db_tx.execute(
                select(LearningEvent).where(
                    LearningEvent.course_id == course.id,
                    LearningEvent.event_type == EventType.QUESTION_ASKED.value,
                )
            )
            .scalars()
            .all()
        )
        assert len(events_cnt) == 3

        # SP-4: Rename conversation
        renamed = client.patch(
            f"/api/v1/conversations/{conv_id}",
            json={"title": "Deadlock Review"},
            headers=_WEB_HEADERS,
        )
        assert renamed.status_code == 200
        assert renamed.json()["title"] == "Deadlock Review"

        # SP-5: Delete conversation
        assert (
            client.delete(f"/api/v1/conversations/{conv_id}", headers=_WEB_HEADERS).status_code
            == 204
        )
        assert client.get(f"/api/v1/conversations/{conv_id}").status_code == 404


def test_study_partner_returns_503_when_llm_not_configured(
    test_settings: Settings, db_tx: Session, tmp_path: Path
) -> None:
    cfg = test_settings.model_copy(
        update={
            "data_dir": tmp_path,
            "llm_provider": "gemini",
            "llm_api_key": SecretStr("CHANGE_ME"),
            "llm_model": "CHANGE_ME",
            "rate_limit_llm_per_minute": 100,
        }
    )
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_db] = lambda: db_tx
    # Do NOT override get_optional_llm_provider so it falls back to get_llm_provider(cfg)

    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/api/v1/users/me").status_code == 200
        course, _topic, _mat = _seed_course_with_ready_material(db_tx, cfg)
        conv = client.post(
            f"/api/v1/courses/{course.id}/conversations", json={}, headers=_WEB_HEADERS
        ).json()
        res = client.post(
            f"/api/v1/conversations/{conv['id']}/messages",
            json={"content": "What is deadlock?"},
            headers=_WEB_HEADERS,
        )
        assert res.status_code == 503
        assert res.json()["error"]["code"] == "llm_not_configured"


def test_study_partner_repair_succeeds_on_second_attempt(
    test_settings: Settings, db_tx: Session, tmp_path: Path
) -> None:
    cfg = test_settings.model_copy(update={"data_dir": tmp_path, "rate_limit_llm_per_minute": 100})
    fake_llm = FakeLLMProvider()
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_db] = lambda: db_tx
    app.dependency_overrides[get_optional_llm_provider] = lambda: fake_llm

    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/api/v1/users/me").status_code == 200
        course, _topic, _mat = _seed_course_with_ready_material(db_tx, cfg)
        conv = client.post(
            f"/api/v1/courses/{course.id}/conversations", json={}, headers=_WEB_HEADERS
        ).json()

        fake_llm.script(
            [
                "{malformed",
                json.dumps(
                    {
                        "answer": "Deadlock requires four conditions [S1].",
                        "grounded": True,
                        "used_sources": ["S1"],
                    }
                ),
            ]
        )
        res = client.post(
            f"/api/v1/conversations/{conv['id']}/messages",
            json={"content": "What are the four necessary conditions for deadlock?"},
            headers=_WEB_HEADERS,
        )
        assert res.status_code == 201
        assert res.json()["assistant_message"]["grounded"] is True
        assert len(fake_llm.calls) == 2

        # allow_general_knowledge=True with non-empty retrieval that returns grounded=False
        # falls back to qa_general_v2 and keeps retrieved sources uncited
        fake_llm.script(
            [
                json.dumps(
                    {
                        "answer": "Not covered in excerpts.",
                        "grounded": False,
                        "used_sources": [],
                    }
                ),
                json.dumps(
                    {
                        "answer": (
                            "> **General knowledge (not from your uploaded materials):**\n\n"
                            "Deadlock avoidance requires knowing future requests."
                        ),
                        "grounded": False,
                        "used_sources": [],
                    }
                ),
            ]
        )
        gk_res = client.post(
            f"/api/v1/conversations/{conv['id']}/messages",
            json={
                "content": "What are the four necessary conditions for deadlock?",
                "allow_general_knowledge": True,
            },
            headers=_WEB_HEADERS,
        )
        assert gk_res.status_code == 201
        gk_msg = gk_res.json()["assistant_message"]
        assert gk_msg["grounded"] is False
        assert "General knowledge" in gk_msg["content"]
        assert len(gk_msg["sources"]) == 1
        assert gk_msg["sources"][0]["cited"] is False

        # Verify invalid LLMInvalidOutput error mapping directly if needed
        _ = LLMInvalidOutput("unused")


def test_study_partner_comparison_question_repairs_prose_into_table(
    test_settings: Settings, db_tx: Session, tmp_path: Path
) -> None:
    cfg = test_settings.model_copy(update={"data_dir": tmp_path, "rate_limit_llm_per_minute": 100})
    fake_llm = FakeLLMProvider()
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_db] = lambda: db_tx
    app.dependency_overrides[get_optional_llm_provider] = lambda: fake_llm

    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/api/v1/users/me").status_code == 200
        course, _topic, _mat = _seed_course_with_ready_material(db_tx, cfg)
        conv = client.post(
            f"/api/v1/courses/{course.id}/conversations", json={}, headers=_WEB_HEADERS
        ).json()

        # First response is prose -> triggers 1 bounded repair -> succeeds with table
        table_answer = (
            "Processes and threads differ in isolation and overhead.\n\n"
            "| Aspect | Process | Thread |\n"
            "| --- | --- | --- |\n"
            "| Memory | Separate address space [S1] | Shared address space [S1] |\n"
            "| Overhead | Higher context-switch cost | Lower context-switch cost |"
        )
        fake_llm.script(
            [
                json.dumps(
                    {
                        "answer": "Processes and threads differ in memory and overhead [S1].",
                        "grounded": True,
                        "used_sources": ["S1"],
                    }
                ),
                json.dumps(
                    {
                        "answer": table_answer,
                        "grounded": True,
                        "used_sources": ["S1"],
                    }
                ),
            ]
        )
        res = client.post(
            f"/api/v1/conversations/{conv['id']}/messages",
            json={
                "content": "Compare the four necessary conditions for deadlock vs mutual exclusion."
            },
            headers=_WEB_HEADERS,
        )
        assert res.status_code == 201
        assert "| Aspect | Process | Thread |" in res.json()["assistant_message"]["content"]
        assert len(fake_llm.calls) == 2
