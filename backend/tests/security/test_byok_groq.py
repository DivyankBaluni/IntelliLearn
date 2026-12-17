"""BYOK per-user Groq API key encryption, isolation, and centralized resolution tests."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.llm.base import LLMNotConfigured
from app.core.config import Settings, get_settings
from app.core.crypto import CryptoConfigError, decrypt_secret, encrypt_secret
from app.core.db import get_db
from app.core.enums import QuizErrorCode
from app.core.logging import redact_sensitive_processor
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.modules.courses.models import Course, Enrollment
from app.modules.materials.models import DocumentChunk, Material
from app.modules.quizzes.models import Quiz
from app.modules.quizzes.service import run_quiz_generation
from app.modules.study_partner.models import Conversation
from app.modules.topics.models import Topic
from app.modules.users.byok import resolve_user_llm_provider, verify_user_llm_key
from app.modules.users.models import User, UserLLMKey
from app.rag.cleaning import CleanedPage
from app.rag.embedder import FakeEmbedder
from app.rag.ingestion import IngestionWorkflow
from app.rag.vector_store import FaissVectorStore

_WEB_HEADERS = {"X-IntelliLearn-Client": "web"}


def _jwt_settings(
    base: Settings, *, global_key: str = "gsk_GLOBAL_DEV_KEY_DO_NOT_FALLBACK"
) -> Settings:
    return base.model_copy(
        update={
            "environment": "test",
            "auth_mode": "jwt",
            "llm_provider": "groq",
            "llm_model": "openai/gpt-oss-120b",
            "llm_api_key": SecretStr(global_key),
            "llm_key_encryption_secret": SecretStr(Fernet.generate_key().decode("utf-8")),
            "jwt_secret_key": SecretStr("test-jwt-signing-key-at-least-32-bytes-long"),
        }
    )


def _create_verified_user(db: Session, email: str, name: str) -> User:
    user = User(
        email=email,
        display_name=name,
        password_hash=hash_password("StrongPassphrase!2026"),
        role="student",
        is_active=True,
        email_verified=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _auth_headers(user: User, settings: Settings) -> dict[str, str]:
    tok, _ = create_access_token(user, settings)
    return {"Authorization": f"Bearer {tok}", **_WEB_HEADERS}


def _make_client(settings: Settings, db: Session) -> TestClient:
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = lambda: db
    return TestClient(app, base_url="http://127.0.0.1")


def test_byok_encryption_rejects_jwt_secret_reuse(test_settings: Settings) -> None:
    cfg = test_settings.model_copy(
        update={
            "jwt_secret_key": SecretStr("same-secret-value-at-least-32-bytes"),
            "llm_key_encryption_secret": SecretStr("same-secret-value-at-least-32-bytes"),
        }
    )
    with pytest.raises(CryptoConfigError, match="JWT_SECRET_KEY"):
        encrypt_secret("gsk_user_secret_key_1234567890", cfg)


def test_byok_crud_encryption_isolation_and_no_leakage(
    test_settings: Settings, db_tx: Session
) -> None:
    cfg = _jwt_settings(test_settings)
    user_a = _create_verified_user(db_tx, f"byok_a_{uuid.uuid4().hex[:6]}@test.local", "User A")
    user_b = _create_verified_user(db_tx, f"byok_b_{uuid.uuid4().hex[:6]}@test.local", "User B")
    key_a = "gsk_user_a_secret_key_111122223333"
    key_b = "gsk_user_b_secret_key_444455556666"

    with _make_client(cfg, db_tx) as client:
        # Initially unconfigured for User A
        r0 = client.get("/api/v1/users/me/llm-key", headers=_auth_headers(user_a, cfg))
        assert r0.status_code == 200
        assert r0.json()["configured"] is False
        assert r0.json()["key_hint"] is None

        # User A saves key -> stored encrypted in DB, never plaintext, never returned
        r1 = client.put(
            "/api/v1/users/me/llm-key",
            json={"api_key": key_a},
            headers=_auth_headers(user_a, cfg),
        )
        assert r1.status_code == 200
        body_a = r1.json()
        assert body_a["configured"] is True
        assert body_a["provider"] == "groq"
        assert body_a["key_hint"] == "gsk_••••3333"
        assert key_a not in json.dumps(body_a)
        assert "encrypted_api_key" not in body_a

        row_a = db_tx.execute(
            select(UserLLMKey).where(UserLLMKey.user_id == user_a.id)
        ).scalar_one()
        assert row_a.encrypted_api_key != key_a
        assert key_a not in row_a.encrypted_api_key
        assert decrypt_secret(row_a.encrypted_api_key, cfg) == key_a

        # User B still unconfigured and cannot see User A's key
        r_b0 = client.get("/api/v1/users/me/llm-key", headers=_auth_headers(user_b, cfg))
        assert r_b0.status_code == 200
        assert r_b0.json()["configured"] is False

        # User B saves a distinct key; User A's key remains untouched
        r_b1 = client.put(
            "/api/v1/users/me/llm-key",
            json={"api_key": key_b},
            headers=_auth_headers(user_b, cfg),
        )
        assert r_b1.status_code == 200
        assert r_b1.json()["key_hint"] == "gsk_••••6666"
        assert key_b not in json.dumps(r_b1.json())

        # User A replaces key, then deletes key
        key_a2 = "gsk_user_a_replaced_key_99990000"
        r2 = client.put(
            "/api/v1/users/me/llm-key",
            json={"api_key": key_a2},
            headers=_auth_headers(user_a, cfg),
        )
        assert r2.status_code == 200
        assert r2.json()["key_hint"] == "gsk_••••0000"

        # User A deletes own key -> User B's key stays intact
        r_del = client.delete("/api/v1/users/me/llm-key", headers=_auth_headers(user_a, cfg))
        assert r_del.status_code == 204
        assert (
            db_tx.execute(
                select(UserLLMKey).where(UserLLMKey.user_id == user_a.id)
            ).scalar_one_or_none()
            is None
        )
        assert (
            db_tx.execute(
                select(UserLLMKey).where(UserLLMKey.user_id == user_b.id)
            ).scalar_one_or_none()
            is not None
        )


def test_byok_test_connection_handles_valid_and_invalid_keys(
    test_settings: Settings, db_tx: Session
) -> None:
    cfg = _jwt_settings(test_settings)
    user = _create_verified_user(db_tx, f"byok_test_{uuid.uuid4().hex[:6]}@test.local", "Tester")

    valid_key = "gsk_valid_" + "0" * 16

    def _mock_handler(request: httpx.Request) -> httpx.Response:
        auth = request.headers.get("Authorization", "")
        if auth == f"Bearer {valid_key}":
            return httpx.Response(200, json={"data": [{"id": "openai/gpt-oss-120b"}]})
        return httpx.Response(401, json={"error": {"message": "Invalid API Key"}})

    transport = httpx.MockTransport(_mock_handler)
    ok_res = verify_user_llm_key(
        db_tx,
        user,
        settings=cfg,
        raw_api_key=valid_key,
        transport=transport,
    )
    assert ok_res.valid is True

    bad_key = "gsk_revoked_" + "0" * 16
    bad_res = verify_user_llm_key(
        db_tx,
        user,
        settings=cfg,
        raw_api_key=bad_key,
        transport=transport,
    )
    assert bad_res.valid is False
    assert bad_key not in bad_res.message


def test_byok_no_silent_fallback_and_per_user_workflow_resolution(
    test_settings: Settings, db_tx: Session, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    global_key = "gsk_GLOBAL_DEVELOPER_KEY_99999999"
    cfg = _jwt_settings(test_settings, global_key=global_key)

    user_a = _create_verified_user(db_tx, f"wf_a_{uuid.uuid4().hex[:6]}@test.local", "WF A")
    user_b = _create_verified_user(db_tx, f"wf_b_{uuid.uuid4().hex[:6]}@test.local", "WF B")
    user_no_key = _create_verified_user(
        db_tx, f"wf_none_{uuid.uuid4().hex[:6]}@test.local", "WF None"
    )
    key_a = "gsk_workflow_user_a_key_11111111"
    key_b = "gsk_workflow_user_b_key_22222222"

    with _make_client(cfg, db_tx) as client:
        assert (
            client.put(
                "/api/v1/users/me/llm-key",
                json={"api_key": key_a},
                headers=_auth_headers(user_a, cfg),
            ).status_code
            == 200
        )
        assert (
            client.put(
                "/api/v1/users/me/llm-key",
                json={"api_key": key_b},
                headers=_auth_headers(user_b, cfg),
            ).status_code
            == 200
        )

    # 1. Missing key NEVER falls back to global_key
    with pytest.raises(LLMNotConfigured, match="Setup"):
        resolve_user_llm_provider(db_tx, user_no_key.id, cfg)

    # 2. Study Partner endpoint rejects missing key with 503 llm_not_configured
    course_none = Course(owner_id=user_no_key.id, title="No Key Course")
    db_tx.add(course_none)
    db_tx.flush()
    db_tx.add(
        Enrollment(user_id=user_no_key.id, course_id=course_none.id, role="owner", status="active")
    )
    topic_none = Topic(course_id=course_none.id, title="General", is_default=True)
    db_tx.add(topic_none)
    db_tx.flush()
    mat_none = Material(
        course_id=course_none.id,
        topic_id=topic_none.id,
        uploaded_by=user_no_key.id,
        title="notes.pdf",
        original_filename="notes.pdf",
        file_size_bytes=100,
        sha256=uuid.uuid4().hex * 2,
        storage_path="x.pdf",
        status="ready",
    )
    db_tx.add(mat_none)
    db_tx.flush()
    db_tx.add(
        DocumentChunk(
            material_id=mat_none.id,
            course_id=course_none.id,
            topic_id=topic_none.id,
            chunk_index=0,
            page_start=1,
            page_end=1,
            content=(
                "CPU scheduling algorithms include First-Come First-Served, Shortest Job First, "
                "and Round Robin with a fixed time quantum. Context switching saves and restores "
                "process control blocks across ready and running states."
            ),
            word_count=32,
            embedding_model="sentence-transformers/all-MiniLM-L6-v2",
        )
    )
    conv_none = Conversation(course_id=course_none.id, user_id=user_no_key.id)
    db_tx.add(conv_none)
    db_tx.commit()

    with _make_client(cfg, db_tx) as client:
        sp_res = client.post(
            f"/api/v1/conversations/{conv_none.id}/messages",
            json={"content": "What is in my notes?", "mode": "qa"},
            headers=_auth_headers(user_no_key, cfg),
        )
        assert sp_res.status_code == 503
        assert sp_res.json()["error"]["code"] == "llm_not_configured"
        assert global_key not in sp_res.text

        qz_res = client.post(
            f"/api/v1/courses/{course_none.id}/quizzes",
            json={"num_questions": 2, "difficulty": "mixed"},
            headers=_auth_headers(user_no_key, cfg),
        )
        assert qz_res.status_code == 503
        assert qz_res.json()["error"]["code"] == "llm_not_configured"

    # 3. Verify User A & User B providers resolve their own distinct keys (not global_key)
    prov_a = resolve_user_llm_provider(db_tx, user_a.id, cfg)
    prov_b = resolve_user_llm_provider(db_tx, user_b.id, cfg)
    assert prov_a._api_key.get_secret_value() == key_a  # type: ignore[attr-defined]
    assert prov_b._api_key.get_secret_value() == key_b  # type: ignore[attr-defined]

    # 4. Background quiz task uses quiz.user_id and fails safely on 401 without leaking key
    quiz_b = Quiz(
        user_id=user_b.id,
        course_id=course_none.id,
        title="BG Quiz",
        difficulty="mixed",
        requested_count=2,
        status="generating",
    )
    db_tx.add(quiz_b)
    db_tx.commit()

    seen_auth_headers: list[str] = []

    def _capture_transport(request: httpx.Request) -> httpx.Response:
        seen_auth_headers.append(request.headers.get("Authorization", ""))
        return httpx.Response(401, json={"error": {"message": "revoked"}})

    monkeypatch.setattr(
        "app.modules.quizzes.service.resolve_user_llm_provider",
        lambda db, uid, s: resolve_user_llm_provider(
            db, uid, s, transport=httpx.MockTransport(_capture_transport)
        ),
    )
    run_quiz_generation(quiz_b.id, cfg, session_factory=lambda: db_tx)
    db_tx.expire_all()
    refreshed_quiz = db_tx.get(Quiz, quiz_b.id)
    assert refreshed_quiz is not None
    assert refreshed_quiz.status == "failed"
    assert refreshed_quiz.error_code == QuizErrorCode.LLM_UNAVAILABLE.value
    assert "Setup" in (refreshed_quiz.error_message or "")
    assert seen_auth_headers == [f"Bearer {key_b}"]
    assert key_b not in (refreshed_quiz.error_message or "")
    assert global_key not in (refreshed_quiz.error_message or "")

    # 5. Background ingestion topic classification resolves material.uploaded_by (never global_key)
    seen_classify_users: list[uuid.UUID] = []

    def _spy_resolve(db: Session, uid: uuid.UUID, s: Settings) -> object:
        seen_classify_users.append(uid)
        raise LLMNotConfigured("no key")

    monkeypatch.setattr("app.modules.users.byok.resolve_user_llm_provider", _spy_resolve)
    runner = IngestionWorkflow(
        session_factory=lambda: db_tx,
        embedder=FakeEmbedder(),
        vector_store=FaissVectorStore(tmp_path),
        settings=cfg,
    )
    runner._classify_and_link_topics(
        db_tx,
        material=mat_none,
        course_title="Test",
        cleaned_pages=[
            CleanedPage(
                page_no=1,
                text="Process Scheduling\nFCFS and SJF.",
                word_count=5,
                is_empty=False,
            )
        ],
        chunk_rows=[
            DocumentChunk(
                material_id=mat_none.id,
                course_id=course_none.id,
                topic_id=topic_none.id,
                chunk_index=0,
                page_start=1,
                page_end=1,
                content="Process Scheduling FCFS and SJF.",
                word_count=5,
                embedding_model="sentence-transformers/all-MiniLM-L6-v2",
            )
        ],
    )
    assert seen_classify_users == [user_no_key.id]


def test_log_redaction_strips_groq_key_values() -> None:
    sample_key = "gsk_live_key_should_never_appear_in_logs_1234"
    event = redact_sensitive_processor(
        None,
        "info",
        {"event": "err", "detail": f"Authorization failed for {sample_key}", "api_key": sample_key},
    )
    serialized = json.dumps(dict(event))
    assert sample_key not in serialized
    assert event["api_key"] == "[REDACTED]"
