"""T-107 MAT-1..5, MAT-7, and AC-MAT-4 API tests."""

from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.enums import EventType
from app.main import create_app
from app.modules.analytics.models import LearningEvent
from app.modules.materials.models import Material

_WEB_HEADERS = {"X-IntelliLearn-Client": "web"}


def _make_pdf_bytes(pages: int = 2, text: str = "Operating systems deadlock notes.") -> bytes:
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Page {i + 1}: {text}")
    data = doc.tobytes()
    doc.close()
    return data


def _make_client(cfg: Settings, db_tx: Session) -> TestClient:
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_db] = lambda: db_tx
    return TestClient(app, base_url="http://127.0.0.1")


def test_materials_upload_list_get_patch_download_delete(
    test_settings: Settings, db_tx: Session, tmp_path: Path
) -> None:
    """MAT-1..5, MAT-7, AC-MAT-4: full storage lifecycle without processing."""
    cfg = test_settings.model_copy(update={"data_dir": tmp_path})
    pdf_bytes = _make_pdf_bytes(pages=3)

    with _make_client(cfg, db_tx) as client:
        c1 = client.post("/api/v1/courses", json={"title": "OS"}, headers=_WEB_HEADERS).json()
        c2 = client.post("/api/v1/courses", json={"title": "DB"}, headers=_WEB_HEADERS).json()
        cid1, cid2 = c1["id"], c2["id"]
        t_deadlock = client.post(
            f"/api/v1/courses/{cid1}/topics",
            json={"title": "Deadlocks"},
            headers=_WEB_HEADERS,
        ).json()
        t_other = client.post(
            f"/api/v1/courses/{cid2}/topics",
            json={"title": "SQL"},
            headers=_WEB_HEADERS,
        ).json()

        # MAT-1: Upload into default General topic
        up = client.post(
            f"/api/v1/courses/{cid1}/materials",
            files={"file": ("unit3.pdf", pdf_bytes, "application/pdf")},
            headers=_WEB_HEADERS,
        )
        assert up.status_code == 202
        mat = up.json()
        mid = mat["id"]
        assert mat["status"] == "uploaded"
        assert mat["page_count"] == 3
        assert mat["title"] == "unit3"
        assert "storage_path" not in mat

        # AC-MAT-4: Duplicate SHA-256 in same course -> 409 duplicate_material
        dup = client.post(
            f"/api/v1/courses/{cid1}/materials",
            files={"file": ("copy.pdf", pdf_bytes, "application/pdf")},
            headers=_WEB_HEADERS,
        )
        assert dup.status_code == 409
        assert dup.json()["error"]["code"] == "duplicate_material"
        assert list((tmp_path / "tmp").iterdir()) == []

        # MAT-2: List
        listed = client.get(f"/api/v1/courses/{cid1}/materials").json()
        assert listed["total"] == 1
        assert listed["items"][0]["id"] == mid

        # MAT-3: track=false vs track=true
        assert client.get(f"/api/v1/materials/{mid}").status_code == 200
        views_before = db_tx.execute(
            select(func.count())
            .select_from(LearningEvent)
            .where(LearningEvent.event_type == EventType.MATERIAL_VIEWED.value)
        ).scalar_one()
        assert views_before == 0

        assert client.get(f"/api/v1/materials/{mid}?track=true").status_code == 200
        views_after = db_tx.execute(
            select(func.count())
            .select_from(LearningEvent)
            .where(LearningEvent.event_type == EventType.MATERIAL_VIEWED.value)
        ).scalar_one()
        assert views_after == 1

        # MAT-4: Patch title & topic_id; cross-course topic -> 422
        patched = client.patch(
            f"/api/v1/materials/{mid}",
            json={"title": "Unit 3 Deadlocks", "topic_id": t_deadlock["id"]},
            headers=_WEB_HEADERS,
        )
        assert patched.status_code == 200
        assert patched.json()["title"] == "Unit 3 Deadlocks"
        assert patched.json()["topic_id"] == t_deadlock["id"]

        bad_move = client.patch(
            f"/api/v1/materials/{mid}",
            json={"topic_id": t_other["id"]},
            headers=_WEB_HEADERS,
        )
        assert bad_move.status_code == 422

        # MAT-4: Busy when processing -> 409 material_busy
        db_mat = db_tx.get(Material, mid)
        assert db_mat is not None
        db_mat.status = "processing"
        db_tx.flush()
        busy = client.patch(
            f"/api/v1/materials/{mid}",
            json={"title": "Blocked"},
            headers=_WEB_HEADERS,
        )
        assert busy.status_code == 409
        assert busy.json()["error"]["code"] == "material_busy"

        # MAT-7: Download file
        dl = client.get(f"/api/v1/materials/{mid}/file")
        assert dl.status_code == 200
        assert dl.headers["content-type"] == "application/pdf"
        assert "attachment" in dl.headers["content-disposition"]
        assert dl.headers["x-content-type-options"] == "nosniff"
        assert dl.content == pdf_bytes

        # MAT-5: Delete removes DB row and stored file
        stored_files = list((tmp_path / "uploads").rglob("*.pdf"))
        assert len(stored_files) == 1
        assert client.delete(f"/api/v1/materials/{mid}", headers=_WEB_HEADERS).status_code == 204
        assert not stored_files[0].exists()
        assert client.get(f"/api/v1/materials/{mid}").status_code == 404
