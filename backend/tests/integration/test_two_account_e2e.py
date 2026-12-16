"""Stage 8 realistic two-account end-to-end product verification (JWT mode)."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.email import clear_dev_outbox, get_dev_outbox
from app.core.security import limiter
from app.main import create_app
from app.modules.materials.models import Material
from app.modules.users.models import User
from app.rag.embedder import FakeEmbedder
from app.rag.ingestion import IngestionWorkflow
from app.rag.runtime import get_vector_store

_WEB_HEADERS = {"X-IntelliLearn-Client": "web"}


def _extract_token(body: str) -> str:
    m = re.search(r"token=([A-Za-z0-9_\-]+)", body)
    assert m is not None
    return m.group(1)


def _make_pdf(path: Path, heading: str, body: str) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 60), heading)
    page.insert_text((50, 100), body)
    doc.save(path)
    doc.close()


def test_two_account_end_to_end_journey_and_isolation(
    test_settings: Settings, tmp_path: Path
) -> None:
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
    engine = create_engine(cfg.database_url, pool_pre_ping=True, future=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    email_a = f"alice.{uuid.uuid4().hex[:8]}@example.com"
    email_b = f"bob.{uuid.uuid4().hex[:8]}@example.com"
    pw = "strong-academic-passphrase-2026"

    pdf_os = tmp_path / "os.pdf"
    _make_pdf(
        pdf_os,
        "1. Virtual Memory",
        "Virtual memory separates logical memory from physical memory frames.\n"
        "Definition: Demand paging loads pages into RAM only when referenced.\n"
        "Page fault handling traps to the OS kernel to fetch pages from disk.\n"
        "Example: LRU page replacement evicts the least recently used frame.\n"
        "Thrashing occurs when working set exceeds available physical frames.\n",
    )
    pdf_cn = tmp_path / "cn.pdf"
    _make_pdf(
        pdf_cn,
        "1. Transport Layer",
        "Transport layer provides end-to-end process-to-process delivery over IP.\n"
        "Definition: TCP uses a three-way handshake to establish reliable connections.\n"
        "Congestion control uses slow start and congestion avoidance windows.\n"
        "Example: Sliding window flow control prevents receiver buffer overflow.\n"
        "UDP offers connectionless low-overhead datagram delivery for real-time apps.\n",
    )

    try:
        app = create_app(cfg)
        app.dependency_overrides[get_settings] = lambda: cfg

        def _override_db():
            with factory() as db:
                yield db

        app.dependency_overrides[get_db] = _override_db

        with TestClient(app, base_url="http://127.0.0.1") as client:
            # --- Register & verify Account A and Account B ---
            for email, name in ((email_a, "Alice"), (email_b, "Bob")):
                r = client.post(
                    "/api/v1/auth/register",
                    json={"email": email, "display_name": name, "password": pw},
                    headers=_WEB_HEADERS,
                )
                assert r.status_code == 201
                tok = _extract_token(get_dev_outbox()[-1].body_text)
                assert (
                    client.post(
                        "/api/v1/auth/verify-email",
                        json={"token": tok},
                        headers=_WEB_HEADERS,
                    ).status_code
                    == 200
                )

            # Login Account A
            tok_a = client.post(
                "/api/v1/auth/login",
                json={"email": email_a, "password": pw},
                headers=_WEB_HEADERS,
            ).json()["access_token"]
            hdr_a = {"Authorization": f"Bearer {tok_a}", **_WEB_HEADERS}

            today = datetime.now(UTC).date()
            # Account A creates Operating Systems subject & uploads PDF
            os_cid = client.post(
                "/api/v1/courses",
                json={
                    "title": "Operating Systems",
                    "target_date": (today + timedelta(days=6)).isoformat(),
                },
                headers=hdr_a,
            ).json()["id"]
            with pdf_os.open("rb") as fh:
                up_os = client.post(
                    f"/api/v1/courses/{os_cid}/materials",
                    files={"file": ("os.pdf", fh, "application/pdf")},
                    headers=hdr_a,
                )
            assert up_os.status_code == 202
            mid_os = uuid.UUID(up_os.json()["id"])
            with factory() as db:
                if (m := db.get(Material, mid_os)) and m.status == "uploaded":
                    IngestionWorkflow(
                        session_factory=factory,
                        embedder=FakeEmbedder(dim=cfg.embedding_dim),
                        vector_store=get_vector_store(cfg),
                        settings=cfg,
                    ).run(mid_os)

            # Inspect & confirm extracted topic
            os_topics = client.get(f"/api/v1/courses/{os_cid}/topics", headers=hdr_a).json()[
                "items"
            ]
            vm_topic = next(t for t in os_topics if "virtual memory" in t["title"].lower())
            assert (
                client.patch(
                    f"/api/v1/topics/{vm_topic['id']}",
                    json={"classification_status": "user_confirmed", "complexity": "medium"},
                    headers=hdr_a,
                ).status_code
                == 200
            )

            # Configure weekly availability + exception, generate timetable
            assert (
                client.put(
                    "/api/v1/availability/weekly",
                    json={
                        "rules": [
                            {"weekday": d, "start_time": "18:00:00", "end_time": "20:00:00"}
                            for d in range(7)
                        ]
                    },
                    headers=hdr_a,
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/api/v1/availability/exceptions",
                    json={
                        "exception_date": (today + timedelta(days=1)).isoformat(),
                        "kind": "unavailable_day",
                    },
                    headers=hdr_a,
                ).status_code
                == 201
            )
            gen1 = client.post(
                "/api/v1/global-planner/generate",
                json={
                    "start_date": today.isoformat(),
                    "end_date": (today + timedelta(days=8)).isoformat(),
                },
                headers=hdr_a,
            )
            assert gen1.status_code == 200
            sid_a = gen1.json()["sessions"][0]["id"]
            assert (
                client.patch(
                    f"/api/v1/global-planner/sessions/{sid_a}",
                    json={"status": "completed"},
                    headers=hdr_a,
                ).status_code
                == 200
            )

            # Add second subject (Computer Networks) & adjust from today
            cn_cid = client.post(
                "/api/v1/courses",
                json={
                    "title": "Computer Networks",
                    "target_date": (today + timedelta(days=10)).isoformat(),
                },
                headers=hdr_a,
            ).json()["id"]
            with pdf_cn.open("rb") as fh:
                up_cn = client.post(
                    f"/api/v1/courses/{cn_cid}/materials",
                    files={"file": ("cn.pdf", fh, "application/pdf")},
                    headers=hdr_a,
                )
            mid_cn = uuid.UUID(up_cn.json()["id"])
            with factory() as db:
                if (m := db.get(Material, mid_cn)) and m.status == "uploaded":
                    IngestionWorkflow(
                        session_factory=factory,
                        embedder=FakeEmbedder(dim=cfg.embedding_dim),
                        vector_store=get_vector_store(cfg),
                        settings=cfg,
                    ).run(mid_cn)

            adj = client.post(
                "/api/v1/global-planner/adjust",
                json={"end_date": (today + timedelta(days=10)).isoformat(), "preview": False},
                headers=hdr_a,
            )
            assert adj.status_code == 200
            assert adj.json()["preserved_completed_count"] == 1

            # Logout & login again -> verify persistence
            assert client.post("/api/v1/auth/logout", headers=hdr_a).status_code == 204
            tok_a2 = client.post(
                "/api/v1/auth/login",
                json={"email": email_a, "password": pw},
                headers=_WEB_HEADERS,
            ).json()["access_token"]
            hdr_a2 = {"Authorization": f"Bearer {tok_a2}", **_WEB_HEADERS}
            assert client.get("/api/v1/courses", headers=hdr_a2).json()["total"] == 2
            assert (
                len(client.get("/api/v1/global-planner/sessions", headers=hdr_a2).json()["items"])
                >= 2
            )

            # Login Account B -> verify total isolation
            tok_b = client.post(
                "/api/v1/auth/login",
                json={"email": email_b, "password": pw},
                headers=_WEB_HEADERS,
            ).json()["access_token"]
            hdr_b = {"Authorization": f"Bearer {tok_b}", **_WEB_HEADERS}
            assert client.get("/api/v1/courses", headers=hdr_b).json()["total"] == 0
            assert client.get(f"/api/v1/courses/{os_cid}", headers=hdr_b).status_code == 404
            assert (
                client.patch(
                    f"/api/v1/global-planner/sessions/{sid_a}",
                    json={"status": "skipped"},
                    headers=hdr_b,
                ).status_code
                == 404
            )
    finally:
        with factory() as db:
            for em in (email_a, email_b):
                u = db.query(User).filter(User.email == em).first()
                if u is not None:
                    db.delete(u)
            db.commit()
        engine.dispose()
