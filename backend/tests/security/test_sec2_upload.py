"""SEC-2, AC-MAT-2, AC-MAT-3: Upload validation, size caps, and path safety tests."""

from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.main import create_app

_WEB_HEADERS = {"X-IntelliLearn-Client": "web"}


def _make_client(cfg: Settings, db_tx: Session) -> TestClient:
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_db] = lambda: db_tx
    return TestClient(app, base_url="http://127.0.0.1")


def _encrypted_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Secret")
    data = doc.tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        owner_pw="owner123",
        user_pw="user123",
    )
    doc.close()
    return data


def _multi_page_pdf_bytes(pages: int) -> bytes:
    doc = pymupdf.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 72), f"Page {i + 1}")
    data = doc.tobytes()
    doc.close()
    return data


def test_sec2_upload_validation_and_path_safety(
    test_settings: Settings, db_tx: Session, tmp_path: Path
) -> None:
    """SEC-2, AC-MAT-2, AC-MAT-3: reject invalid, oversize, encrypted, corrupt, over-page PDFs."""
    cfg = test_settings.model_copy(
        update={
            "data_dir": tmp_path,
            "max_upload_mb": 1,
            "max_pdf_pages": 5,
        }
    )

    with _make_client(cfg, db_tx) as client:
        course = client.post("/api/v1/courses", json={"title": "Sec"}, headers=_WEB_HEADERS).json()
        cid = course["id"]

        # AC-MAT-2: .txt renamed to .pdf (wrong magic bytes) -> 415 invalid_file_type
        r_magic = client.post(
            f"/api/v1/courses/{cid}/materials",
            files={"file": ("notes.pdf", b"plain text not a pdf", "application/pdf")},
            headers=_WEB_HEADERS,
        )
        assert r_magic.status_code == 415
        assert r_magic.json()["error"]["code"] == "invalid_file_type"

        # Wrong extension -> 415
        r_ext = client.post(
            f"/api/v1/courses/{cid}/materials",
            files={"file": ("script.exe", b"%PDF-1.4\n", "application/pdf")},
            headers=_WEB_HEADERS,
        )
        assert r_ext.status_code == 415

        # AC-MAT-3: Oversize -> 413 file_too_large and no residual temp/upload files
        oversize = b"%PDF-1.4\n" + (b"0" * (1024 * 1024 + 1024))
        r_big = client.post(
            f"/api/v1/courses/{cid}/materials",
            files={"file": ("big.pdf", oversize, "application/pdf")},
            headers=_WEB_HEADERS,
        )
        assert r_big.status_code == 413
        assert r_big.json()["error"]["code"] == "file_too_large"
        assert list((tmp_path / "tmp").iterdir()) == []
        assert list((tmp_path / "uploads").rglob("*")) == []

        # Polyglot / corrupt PDF -> 422 pdf_corrupt
        r_corrupt = client.post(
            f"/api/v1/courses/{cid}/materials",
            files={
                "file": (
                    "poly.pdf",
                    b"%PDF-1.4\n<html><script>alert(1)</script></html>",
                    "application/pdf",
                )
            },
            headers=_WEB_HEADERS,
        )
        assert r_corrupt.status_code == 422
        assert r_corrupt.json()["error"]["code"] == "pdf_corrupt"

        # Encrypted PDF -> 422 pdf_encrypted
        r_enc = client.post(
            f"/api/v1/courses/{cid}/materials",
            files={"file": ("locked.pdf", _encrypted_pdf_bytes(), "application/pdf")},
            headers=_WEB_HEADERS,
        )
        assert r_enc.status_code == 422
        assert r_enc.json()["error"]["code"] == "pdf_encrypted"

        # Too many pages -> 422 pdf_too_many_pages
        r_pages = client.post(
            f"/api/v1/courses/{cid}/materials",
            files={"file": ("many.pdf", _multi_page_pdf_bytes(6), "application/pdf")},
            headers=_WEB_HEADERS,
        )
        assert r_pages.status_code == 422
        assert r_pages.json()["error"]["code"] == "pdf_too_many_pages"

        # Path-traversal filename + null byte -> sanitised, stored strictly under uploads/
        r_trav = client.post(
            f"/api/v1/courses/{cid}/materials",
            files={"file": ("../../evil\x00name.pdf", _multi_page_pdf_bytes(1), "application/pdf")},
            headers=_WEB_HEADERS,
        )
        assert r_trav.status_code == 202
        mat = r_trav.json()
        assert "/" not in mat["original_filename"]
        assert "\\" not in mat["original_filename"]
        assert "\x00" not in mat["original_filename"]
        stored = list((tmp_path / "uploads").rglob("*.pdf"))
        assert len(stored) == 1
        assert stored[0].name == f"{mat['id']}.pdf"
