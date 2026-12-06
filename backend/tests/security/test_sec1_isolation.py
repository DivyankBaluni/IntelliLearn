"""SEC-1 / AC-LMS-4: Cross-user isolation returns 404 (never 403) on courses and topics."""

from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import get_current_user
from app.main import create_app
from app.modules.users.models import User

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
