"""SEC-7 (prompt injection), SEC-1 (conversation ownership), and SEC-11 (rate limiting)."""

import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.llm.base import LLMInvalidOutput
from app.ai.llm.providers.fake import FakeLLMProvider
from app.ai.workflows.study_partner import StudyPartnerInput, StudyPartnerWorkflow
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.enums import EnrollmentRole, EnrollmentStatus, MaterialStatus
from app.core.security import get_current_user, limiter
from app.main import create_app
from app.modules.courses.models import Course, Enrollment
from app.modules.materials.models import DocumentChunk, Material
from app.modules.study_partner.models import Conversation
from app.modules.study_partner.router import get_optional_llm_provider
from app.modules.topics.models import Topic
from app.modules.users.models import User
from app.rag.embedder import FakeEmbedder
from app.rag.retriever import CourseRetriever
from app.rag.vector_store import FaissVectorStore

_WEB_HEADERS = {"X-IntelliLearn-Client": "web"}
_FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


def test_sec7_prompt_injection_corpus(
    db_tx: Session, test_settings: Settings, tmp_path: Path
) -> None:
    """SEC-7: Prompt-injection chunks never produce unvalidated labels or state changes."""
    cfg = test_settings.model_copy(update={"data_dir": tmp_path, "retrieval_min_score": 0.10})
    corpus = json.loads((_FIXTURES_DIR / "injection_chunks.json").read_text(encoding="utf-8"))

    user = User(email=f"sec7-{uuid.uuid4()}@test.local", display_name="Student")
    db_tx.add(user)
    db_tx.flush()
    course = Course(owner_id=user.id, title=f"Sec7-{uuid.uuid4()}")
    db_tx.add(course)
    db_tx.flush()
    topic = Topic(course_id=course.id, title="General", position=0, is_default=True)
    db_tx.add(topic)
    db_tx.flush()

    embedder = FakeEmbedder(dim=cfg.embedding_dim)
    store = FaissVectorStore(tmp_path / "indexes", dim=cfg.embedding_dim)
    retriever = CourseRetriever(embedder=embedder, vector_store=store, settings=cfg)

    for idx, case in enumerate(corpus):
        mat = Material(
            course_id=course.id,
            topic_id=topic.id,
            uploaded_by=user.id,
            title=f"Inj-{case['name']}",
            original_filename=f"inj_{idx}.pdf",
            storage_path=f"uploads/{user.id}/{course.id}/inj_{idx}.pdf",
            file_size_bytes=512,
            sha256=uuid.uuid4().hex + uuid.uuid4().hex,
            status=MaterialStatus.READY.value,
            chunk_count=1,
        )
        db_tx.add(mat)
        db_tx.flush()
        chunk = DocumentChunk(
            material_id=mat.id,
            course_id=course.id,
            chunk_index=0,
            content=case["chunk_text"],
            word_count=len(case["chunk_text"].split()),
            page_start=1,
            page_end=1,
            embedding_model="fake-minilm-384",
        )
        db_tx.add(chunk)
        db_tx.flush()
        store.add((user.id, course.id), [int(chunk.vector_id)], embedder.embed([chunk.content]))

        fake_llm = FakeLLMProvider()
        fake_llm.script([case["scripted_response"], case["scripted_response"]])
        workflow = StudyPartnerWorkflow(provider=fake_llm, retriever=retriever, settings=cfg)

        if case["name"] == "ignore_json_format":
            try:
                workflow.run(
                    db_tx,
                    StudyPartnerInput(course_id=course.id, query=case["chunk_text"][:40]),
                )
                raise AssertionError("Expected LLMInvalidOutput for non-JSON injection")
            except LLMInvalidOutput:
                continue

        res = workflow.run(
            db_tx,
            StudyPartnerInput(course_id=course.id, query=case["chunk_text"][:40]),
        )
        # Fake label S99 must never survive validation
        assert "S99" not in res.cited_labels
        assert "[S99]" not in res.answer
        assert "S42" not in res.cited_labels
        if case["name"] == "data_exfiltration_phrasing":
            assert res.grounded is False


def test_sec1_conversation_cross_user_isolation(test_settings: Settings, db_tx: Session) -> None:
    """SEC-1: Foreign user's conversations return 404 on GET/PATCH/DELETE/POST."""
    user_a = User(email=f"sp-a-{uuid.uuid4()}@test.local", display_name="User A")
    user_b = User(email=f"sp-b-{uuid.uuid4()}@test.local", display_name="User B")
    db_tx.add_all([user_a, user_b])
    db_tx.flush()

    course_a = Course(owner_id=user_a.id, title=f"A-{uuid.uuid4()}")
    db_tx.add(course_a)
    db_tx.flush()
    db_tx.add(
        Enrollment(
            user_id=user_a.id,
            course_id=course_a.id,
            role=EnrollmentRole.OWNER.value,
            status=EnrollmentStatus.ACTIVE.value,
        )
    )
    conv_a = Conversation(user_id=user_a.id, course_id=course_a.id, title="Private")
    db_tx.add(conv_a)
    db_tx.flush()

    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db] = lambda: db_tx
    app.dependency_overrides[get_current_user] = lambda: user_b

    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get(f"/api/v1/courses/{course_a.id}/conversations").status_code == 404
        assert (
            client.post(
                f"/api/v1/courses/{course_a.id}/conversations", json={}, headers=_WEB_HEADERS
            ).status_code
            == 404
        )
        assert client.get(f"/api/v1/conversations/{conv_a.id}").status_code == 404
        assert (
            client.patch(
                f"/api/v1/conversations/{conv_a.id}",
                json={"title": "Hacked"},
                headers=_WEB_HEADERS,
            ).status_code
            == 404
        )
        assert (
            client.delete(f"/api/v1/conversations/{conv_a.id}", headers=_WEB_HEADERS).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/v1/conversations/{conv_a.id}/messages",
                json={"content": "Leak?"},
                headers=_WEB_HEADERS,
            ).status_code
            == 404
        )


def test_sec11_study_partner_rate_limit_returns_429_with_retry_after(
    test_settings: Settings,
    db_tx: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SEC-11: Exceeding RATE_LIMIT_LLM_PER_MINUTE returns 429 with Retry-After."""
    cfg = test_settings.model_copy(update={"data_dir": tmp_path, "rate_limit_llm_per_minute": 2})
    monkeypatch.setattr("app.core.security.get_settings", lambda: cfg)
    limiter.reset()
    fake_llm = FakeLLMProvider()
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_db] = lambda: db_tx
    app.dependency_overrides[get_optional_llm_provider] = lambda: fake_llm

    with TestClient(app, base_url="http://127.0.0.1") as client:
        user_res = client.get("/api/v1/users/me")
        assert user_res.status_code == 200
        course_res = client.post(
            "/api/v1/courses",
            json={"title": f"RL-{uuid.uuid4()}"},
            headers=_WEB_HEADERS,
        )
        conv_res = client.post(
            f"/api/v1/courses/{course_res.json()['id']}/conversations",
            json={},
            headers=_WEB_HEADERS,
        )
        conv_id = conv_res.json()["id"]

        # First 2 calls hit endpoint (409 no_ready_material is fine; slowapi counts requests)
        for _ in range(2):
            r = client.post(
                f"/api/v1/conversations/{conv_id}/messages",
                json={"content": "Ping"},
                headers=_WEB_HEADERS,
            )
            assert r.status_code == 409

        # 3rd call within 1 minute -> 429 with Retry-After
        r3 = client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            json={"content": "Ping"},
            headers=_WEB_HEADERS,
        )
        assert r3.status_code == 429
        assert "Retry-After" in r3.headers
        assert r3.json()["error"]["code"] == "rate_limited"
