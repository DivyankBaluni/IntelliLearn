"""SEC-1 / AC-LMS-4: Cross-user isolation returns 404 (never 403) on courses and topics."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.email import clear_dev_outbox, get_dev_outbox
from app.core.security import get_current_user, limiter
from app.main import create_app
from app.modules.materials.models import Material
from app.modules.users.models import User
from app.rag.embedder import FakeEmbedder
from app.rag.ingestion import IngestionWorkflow
from app.rag.runtime import get_vector_store

_WEB_HEADERS = {"X-IntelliLearn-Client": "web"}


def _tiny_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Alice private notes.")
    data = doc.tobytes()
    doc.close()
    return data


def test_sec1_cross_user_courses_topics_and_materials_return_404(
    test_settings: Settings, db_tx: Session, tmp_path: Path
) -> None:
    """User B attempting to read/modify/delete User A's course, topic, or material gets 404."""
    cfg = test_settings.model_copy(update={"data_dir": tmp_path})
    user_a = User(email="alice@example.com", display_name="Alice")
    user_b = User(email="bob@example.com", display_name="Bob")
    db_tx.add_all([user_a, user_b])
    db_tx.flush()

    active_user = {"user": user_a}
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_db] = lambda: db_tx
    app.dependency_overrides[get_current_user] = lambda: active_user["user"]

    with TestClient(app, base_url="http://127.0.0.1") as client:
        course = client.post(
            "/api/v1/courses", json={"title": "Alice Course"}, headers=_WEB_HEADERS
        ).json()
        cid = course["id"]
        topic = client.post(
            f"/api/v1/courses/{cid}/topics", json={"title": "Alice Topic"}, headers=_WEB_HEADERS
        ).json()
        tid = topic["id"]
        mat = client.post(
            f"/api/v1/courses/{cid}/materials",
            files={"file": ("alice.pdf", _tiny_pdf_bytes(), "application/pdf")},
            headers=_WEB_HEADERS,
        ).json()
        mid = mat["id"]

        # Switch to User B
        active_user["user"] = user_b

        assert client.get("/api/v1/courses").json()["total"] == 0
        assert client.get(f"/api/v1/courses/{cid}").status_code == 404
        assert (
            client.patch(
                f"/api/v1/courses/{cid}", json={"title": "Hijack"}, headers=_WEB_HEADERS
            ).status_code
            == 404
        )
        assert client.delete(f"/api/v1/courses/{cid}", headers=_WEB_HEADERS).status_code == 404
        assert client.get(f"/api/v1/courses/{cid}/progress").status_code == 404
        assert (
            client.post(
                f"/api/v1/courses/{cid}/topics", json={"title": "X"}, headers=_WEB_HEADERS
            ).status_code
            == 404
        )
        assert client.get(f"/api/v1/courses/{cid}/topics").status_code == 404
        assert client.get(f"/api/v1/topics/{tid}").status_code == 404
        assert (
            client.patch(
                f"/api/v1/topics/{tid}", json={"title": "Hijack"}, headers=_WEB_HEADERS
            ).status_code
            == 404
        )
        assert client.delete(f"/api/v1/topics/{tid}", headers=_WEB_HEADERS).status_code == 404
        assert (
            client.put(
                f"/api/v1/topics/{tid}/prerequisites",
                json={"prerequisite_topic_ids": []},
                headers=_WEB_HEADERS,
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/v1/courses/{cid}/materials",
                files={"file": ("bob.pdf", _tiny_pdf_bytes(), "application/pdf")},
                headers=_WEB_HEADERS,
            ).status_code
            == 404
        )
        assert client.get(f"/api/v1/courses/{cid}/materials").status_code == 404
        assert client.get(f"/api/v1/materials/{mid}").status_code == 404
        assert (
            client.patch(
                f"/api/v1/materials/{mid}", json={"title": "Hijack"}, headers=_WEB_HEADERS
            ).status_code
            == 404
        )
        assert client.delete(f"/api/v1/materials/{mid}", headers=_WEB_HEADERS).status_code == 404
        assert client.get(f"/api/v1/materials/{mid}/file").status_code == 404


def test_sec1_jwt_multi_user_full_isolation(
    test_settings: Settings, db_tx: Session, tmp_path: Path
) -> None:
    """Two real JWT users cannot read, modify, or delete each other's resources."""
    limiter.reset()
    cfg = test_settings.model_copy(
        update={
            "auth_mode": "jwt",
            "allow_registration": True,
            "email_verification_required": False,
            "serve_frontend": False,
            "data_dir": tmp_path,
        }
    )
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_db] = lambda: db_tx

    with TestClient(app, base_url="http://127.0.0.1") as client:
        for email, name in (("user_a@example.com", "User A"), ("user_b@example.com", "User B")):
            reg = client.post(
                "/api/v1/auth/register",
                json={
                    "email": email,
                    "display_name": name,
                    "password": "test-pass-2222",
                },
                headers=_WEB_HEADERS,
            )
            assert reg.status_code == 201

        tok_a = client.post(
            "/api/v1/auth/login",
            json={"email": "user_a@example.com", "password": "test-pass-2222"},
            headers=_WEB_HEADERS,
        ).json()["access_token"]
        tok_b = client.post(
            "/api/v1/auth/login",
            json={"email": "user_b@example.com", "password": "test-pass-2222"},
            headers=_WEB_HEADERS,
        ).json()["access_token"]

        hdr_a = {"Authorization": f"Bearer {tok_a}", **_WEB_HEADERS}
        hdr_b = {"Authorization": f"Bearer {tok_b}", **_WEB_HEADERS}

        # User A creates course, topic, conversation, quiz, recommendations, study plan
        cid = client.post("/api/v1/courses", json={"title": "A OS"}, headers=hdr_a).json()["id"]
        tid = client.post(
            f"/api/v1/courses/{cid}/topics", json={"title": "A Paging"}, headers=hdr_a
        ).json()["id"]
        conv_id = client.post(
            f"/api/v1/courses/{cid}/conversations", json={"title": "A Chat"}, headers=hdr_a
        ).json()["id"]
        today = datetime.now(UTC).date()
        plan_id = client.post(
            f"/api/v1/courses/{cid}/study-plans",
            json={
                "title": "A Plan",
                "start_date": today.isoformat(),
                "end_date": (today + timedelta(days=6)).isoformat(),
                "daily_minutes": 60,
                "study_weekdays": [0, 1, 2, 3, 4, 5, 6],
            },
            headers=hdr_a,
        ).json()["id"]
        client.post(f"/api/v1/courses/{cid}/recommendations/refresh", headers=hdr_a)

        # User A availability exception & global session
        exc_id = client.post(
            "/api/v1/availability/exceptions",
            json={"exception_date": "2026-12-10", "kind": "unavailable_day"},
            headers=hdr_a,
        ).json()["id"]
        sess_id = client.post(
            "/api/v1/global-planner/sessions",
            json={
                "course_id": cid,
                "topic_id": tid,
                "session_date": "2026-12-11",
                "start_time": "18:00:00",
                "end_time": "18:45:00",
                "session_type": "learning",
                "title": "A Private Session",
            },
            headers=hdr_a,
        ).json()["id"]

        # User B sees 0 courses/sessions and receives 404 on every User A resource
        assert client.get("/api/v1/courses", headers=hdr_b).json()["total"] == 0
        assert client.get("/api/v1/global-planner/sessions", headers=hdr_b).json()["items"] == []
        for method, path in (
            ("GET", f"/api/v1/courses/{cid}"),
            ("GET", f"/api/v1/courses/{cid}/topics"),
            ("GET", f"/api/v1/topics/{tid}"),
            ("GET", f"/api/v1/courses/{cid}/conversations"),
            ("GET", f"/api/v1/conversations/{conv_id}"),
            ("GET", f"/api/v1/courses/{cid}/quizzes"),
            ("GET", f"/api/v1/courses/{cid}/analytics/overview"),
            ("GET", f"/api/v1/courses/{cid}/analytics/topics"),
            ("GET", f"/api/v1/courses/{cid}/recommendations"),
            ("GET", f"/api/v1/courses/{cid}/study-plans"),
            ("GET", f"/api/v1/study-plans/{plan_id}"),
            ("DELETE", f"/api/v1/study-plans/{plan_id}"),
            ("DELETE", f"/api/v1/availability/exceptions/{exc_id}"),
            ("PATCH", f"/api/v1/global-planner/sessions/{sess_id}"),
            ("DELETE", f"/api/v1/global-planner/sessions/{sess_id}"),
            ("DELETE", f"/api/v1/courses/{cid}"),
        ):
            res = client.request(
                method,
                path,
                json={"status": "completed"} if method == "PATCH" else None,
                headers=hdr_b,
            )
            assert res.status_code == 404, f"{method} {path} returned {res.status_code}"


def _make_text_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 60), text)
    data = doc.tobytes()
    doc.close()
    return data


def test_sec1_two_account_alice_and_bob_strict_isolation(
    test_settings: Settings, db_tx: Session, tmp_path: Path
) -> None:
    """Mandatory two-account isolation test with alice.sec and bob.sec across all resources."""
    limiter.reset()
    clear_dev_outbox()
    cfg = test_settings.model_copy(
        update={
            "auth_mode": "jwt",
            "allow_registration": True,
            "email_verification_required": True,
            "serve_frontend": False,
            "data_dir": tmp_path,
        }
    )
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_db] = lambda: db_tx

    alice_email = "alice.sec@intellilearn.test"
    bob_email = "bob.sec@intellilearn.test"
    pw_a = "AliceSecurePassphrase!2026"
    pw_b = "BobSecurePassphrase!2026"
    # Clear any committed test users (e.g., from Playwright JWT E2E) inside this rolled-back tx.
    db_tx.execute(delete(User).where(User.email.in_([alice_email, bob_email])))
    db_tx.flush()

    with TestClient(app, base_url="http://127.0.0.1") as client:
        for em, nm, pw in ((alice_email, "Alice Sec", pw_a), (bob_email, "Bob Sec", pw_b)):
            reg = client.post(
                "/api/v1/auth/register",
                json={"email": em, "display_name": nm, "password": pw},
                headers=_WEB_HEADERS,
            )
            assert reg.status_code == 201
            body = get_dev_outbox()[-1].body_text
            tok = body.split("token=")[1].split()[0]
            assert (
                client.post(
                    "/api/v1/auth/verify-email", json={"token": tok}, headers=_WEB_HEADERS
                ).status_code
                == 200
            )

        tok_a = client.post(
            "/api/v1/auth/login",
            json={"email": alice_email, "password": pw_a},
            headers=_WEB_HEADERS,
        ).json()["access_token"]
        tok_b = client.post(
            "/api/v1/auth/login", json={"email": bob_email, "password": pw_b}, headers=_WEB_HEADERS
        ).json()["access_token"]
        hdr_a = {"Authorization": f"Bearer {tok_a}", **_WEB_HEADERS}
        hdr_b = {"Authorization": f"Bearer {tok_b}", **_WEB_HEADERS}

        today = datetime.now(UTC).date()
        # Both accounts create distinct subjects, topics, and materials
        a_cid = client.post(
            "/api/v1/courses",
            json={
                "title": "Alice Operating Systems",
                "target_date": (today + timedelta(days=7)).isoformat(),
            },
            headers=hdr_a,
        ).json()["id"]
        b_cid = client.post(
            "/api/v1/courses",
            json={
                "title": "Bob Computer Networks",
                "target_date": (today + timedelta(days=9)).isoformat(),
            },
            headers=hdr_b,
        ).json()["id"]

        a_tid = client.post(
            f"/api/v1/courses/{a_cid}/topics", json={"title": "Alice Deadlocks"}, headers=hdr_a
        ).json()["id"]
        b_tid = client.post(
            f"/api/v1/courses/{b_cid}/topics", json={"title": "Bob TCP Reno"}, headers=hdr_b
        ).json()["id"]

        a_pdf = _make_text_pdf(
            "1. Alice Deadlocks\n"
            "Deadlock requires mutual exclusion, hold and wait, "
            "no preemption, and circular wait.\n" * 6
        )
        b_pdf = _make_text_pdf(
            "1. Bob TCP Reno\n"
            "TCP Reno congestion control uses slow start, fast retransmit, and fast recovery.\n" * 6
        )
        a_mid = client.post(
            f"/api/v1/courses/{a_cid}/materials",
            files={"file": ("alice_os.pdf", a_pdf, "application/pdf")},
            headers=hdr_a,
        ).json()["id"]
        b_mid = client.post(
            f"/api/v1/courses/{b_cid}/materials",
            files={"file": ("bob_cn.pdf", b_pdf, "application/pdf")},
            headers=hdr_b,
        ).json()["id"]

        # Complete ingestion synchronously against db_tx if still uploaded
        class _TxCtx:
            def __init__(self, s: Session) -> None:
                self._s = s

            def __enter__(self) -> Session:
                return self._s

            def __exit__(self, *args: object) -> None:
                return None

        for mid_str in (a_mid, b_mid):
            mat = db_tx.get(Material, uuid.UUID(mid_str))
            if mat and mat.status == "uploaded":
                IngestionWorkflow(
                    session_factory=lambda: _TxCtx(db_tx),  # type: ignore[arg-type,return-value]
                    embedder=FakeEmbedder(dim=cfg.embedding_dim),
                    vector_store=get_vector_store(cfg),
                    settings=cfg,
                ).run(mat.id)

        # Study partner conversations + quizzes + study plans + global sessions
        a_conv = client.post(
            f"/api/v1/courses/{a_cid}/conversations",
            json={"topic_id": a_tid, "title": "Alice SP"},
            headers=hdr_a,
        ).json()["id"]
        b_conv = client.post(
            f"/api/v1/courses/{b_cid}/conversations",
            json={"topic_id": b_tid, "title": "Bob SP"},
            headers=hdr_b,
        ).json()["id"]

        a_msg = client.post(
            f"/api/v1/conversations/{a_conv}/messages",
            json={"content": "What are the deadlock conditions?", "mode": "qa"},
            headers=hdr_a,
        )
        assert a_msg.status_code == 201
        # Verify Alice's retrieval sources never cite Bob's material
        for src in a_msg.json()["assistant_message"]["sources"]:
            assert src["material_id"] != b_mid

        a_quiz = client.post(
            f"/api/v1/courses/{a_cid}/quizzes",
            json={"topic_id": a_tid, "num_questions": 2, "difficulty": "easy"},
            headers=hdr_a,
        ).json()["id"]
        b_quiz = client.post(
            f"/api/v1/courses/{b_cid}/quizzes",
            json={"topic_id": b_tid, "num_questions": 2, "difficulty": "easy"},
            headers=hdr_b,
        ).json()["id"]

        a_plan = client.post(
            f"/api/v1/courses/{a_cid}/study-plans",
            json={
                "start_date": today.isoformat(),
                "end_date": (today + timedelta(days=5)).isoformat(),
                "daily_minutes": 60,
                "study_weekdays": [0, 1, 2, 3, 4, 5, 6],
            },
            headers=hdr_a,
        ).json()["id"]
        b_plan = client.post(
            f"/api/v1/courses/{b_cid}/study-plans",
            json={
                "start_date": today.isoformat(),
                "end_date": (today + timedelta(days=5)).isoformat(),
                "daily_minutes": 60,
                "study_weekdays": [0, 1, 2, 3, 4, 5, 6],
            },
            headers=hdr_b,
        ).json()["id"]

        a_sess = client.post(
            "/api/v1/global-planner/sessions",
            json={
                "course_id": a_cid,
                "topic_id": a_tid,
                "session_date": today.isoformat(),
                "start_time": "17:00:00",
                "end_time": "17:45:00",
                "session_type": "learning",
                "title": "Alice Session",
            },
            headers=hdr_a,
        ).json()["id"]

        # Alice sees only Alice's courses; Bob sees only Bob's courses
        a_courses = client.get("/api/v1/courses", headers=hdr_a).json()["items"]
        b_courses = client.get("/api/v1/courses", headers=hdr_b).json()["items"]
        assert [c["id"] for c in a_courses] == [a_cid]
        assert [c["id"] for c in b_courses] == [b_cid]

        # Cross-account read/write/nested attacks must ALL return 404 (never 200 or 422 leak)
        assert client.get(f"/api/v1/materials/{b_mid}", headers=hdr_a).status_code == 404
        assert client.get(f"/api/v1/materials/{a_mid}/file", headers=hdr_b).status_code == 404
        assert client.get(f"/api/v1/materials/{b_mid}/chunks", headers=hdr_a).status_code == 404
        assert client.get(f"/api/v1/conversations/{a_conv}", headers=hdr_b).status_code == 404
        assert (
            client.post(
                f"/api/v1/conversations/{a_conv}/messages",
                json={"content": "Leak?", "mode": "qa"},
                headers=hdr_b,
            ).status_code
            == 404
        )
        assert client.get(f"/api/v1/quizzes/{b_quiz}", headers=hdr_a).status_code == 404
        assert client.post(f"/api/v1/quizzes/{b_quiz}/attempts", headers=hdr_a).status_code == 404
        assert (
            client.post(
                f"/api/v1/courses/{a_cid}/recommendations/refresh",
                headers=hdr_b,
            ).status_code
            == 404
        )
        assert client.get(f"/api/v1/study-plans/{b_plan}", headers=hdr_a).status_code == 404
        assert (
            client.get(
                f"/api/v1/global-planner/sessions?course_id={a_cid}",
                headers=hdr_b,
            ).status_code
            == 404
        )
        assert (
            client.patch(
                f"/api/v1/global-planner/sessions/{a_sess}",
                json={"status": "completed"},
                headers=hdr_b,
            ).status_code
            == 404
        )
        # Nested cross-account ID injection checks
        assert (
            client.put(
                f"/api/v1/topics/{b_tid}/prerequisites",
                json={"prerequisite_topic_ids": [a_tid]},
                headers=hdr_b,
            ).status_code
            == 404
        )
        assert (
            client.patch(
                f"/api/v1/materials/{b_mid}",
                json={"topic_id": a_tid},
                headers=hdr_b,
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/v1/study-plans/{b_plan}/tasks",
                json={
                    "topic_id": b_tid,
                    "title": "Injected material",
                    "task_type": "read",
                    "due_date": today.isoformat(),
                    "estimated_minutes": 30,
                    "material_id": a_mid,
                },
                headers=hdr_b,
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/v1/topics/{b_tid}/merge",
                json={"source_topic_id": a_tid},
                headers=hdr_b,
            ).status_code
            == 404
        )
        # Legitimate cross-account deletes remain rejected
        assert client.delete(f"/api/v1/materials/{a_mid}", headers=hdr_b).status_code == 404
        assert client.delete(f"/api/v1/courses/{a_cid}", headers=hdr_b).status_code == 404
        assert client.delete(f"/api/v1/conversations/{b_conv}", headers=hdr_a).status_code == 404
        assert client.delete(f"/api/v1/quizzes/{a_quiz}", headers=hdr_b).status_code == 404
        assert client.delete(f"/api/v1/study-plans/{a_plan}", headers=hdr_b).status_code == 404

        # Verify Bob can download Bob's PDF and Alice can download Alice's PDF
        assert client.get(f"/api/v1/materials/{a_mid}/file", headers=hdr_a).status_code == 200
        assert client.get(f"/api/v1/materials/{b_mid}/file", headers=hdr_b).status_code == 200


def test_sec1_single_user_mode_blocks_auth_endpoints_and_bearer(
    test_settings: Settings, db_tx: Session
) -> None:
    """In single_user mode, /auth/register, /auth/login, and Bearer tokens must be rejected."""
    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db] = lambda: db_tx

    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert (
            client.post(
                "/api/v1/auth/register",
                json={
                    "email": "x@example.com",
                    "display_name": "X",
                    "password": "strong-password-123",
                },
                headers=_WEB_HEADERS,
            ).status_code
            == 409
        )
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "x@example.com", "password": "strong-password-123"},
                headers=_WEB_HEADERS,
            ).status_code
            == 409
        )
        assert (
            client.get(
                "/api/v1/courses",
                headers={"Authorization": "Bearer fake-token", **_WEB_HEADERS},
            ).status_code
            == 401
        )
