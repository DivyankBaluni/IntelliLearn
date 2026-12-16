"""Stage 5 integration test: complete learning loop with consistent topic identity."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.main import create_app
from app.modules.courses.models import Course
from app.modules.materials.models import Material
from app.modules.planner.models import UserAvailabilityRule, UserPlannerPreference
from app.modules.users.models import User
from app.rag.embedder import FakeEmbedder
from app.rag.ingestion import IngestionWorkflow
from app.rag.runtime import get_vector_store

_WEB_HEADERS = {"X-IntelliLearn-Client": "web"}


def test_complete_learning_loop_end_to_end(test_settings: Settings, tmp_path: Path) -> None:
    cfg = test_settings.model_copy(update={"data_dir": tmp_path})
    engine = create_engine(cfg.database_url, pool_pre_ping=True, future=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    course_id: uuid.UUID | None = None

    pdf_path = tmp_path / "loop_notes.pdf"
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((50, 60), "1. Process Synchronization")
    p1.insert_text(
        (50, 100),
        "Process synchronization coordinates concurrent processes accessing shared memory.\n"
        "Definition: A race condition occurs when output depends on execution order.\n"
        "Semaphores use wait and signal operations to enforce mutual exclusion.\n"
        "Example: Bounded buffer producer consumer problem uses counting semaphores.\n"
        "Monitors encapsulate shared variables and condition variables safely.\n"
        "Mutex locks protect critical sections from simultaneous thread entry.\n"
        "Deadlock and starvation must be avoided when designing synchronization protocols.\n",
    )
    doc.save(pdf_path)
    doc.close()

    try:
        app = create_app(cfg)
        app.dependency_overrides[get_settings] = lambda: cfg

        def _override_db():
            with factory() as db:
                yield db

        app.dependency_overrides[get_db] = _override_db

        with TestClient(app, base_url="http://127.0.0.1") as client:
            today = datetime.now(UTC).date()
            cid = client.post(
                "/api/v1/courses",
                json={
                    "title": f"Loop-OS-{uuid.uuid4()}",
                    "target_date": (today + timedelta(days=7)).isoformat(),
                },
                headers=_WEB_HEADERS,
            ).json()["id"]
            course_id = uuid.UUID(cid)

            # 1. Upload & ingest PDF
            with pdf_path.open("rb") as fh:
                up = client.post(
                    f"/api/v1/courses/{cid}/materials",
                    files={"file": ("loop_notes.pdf", fh, "application/pdf")},
                    headers=_WEB_HEADERS,
                )
            assert up.status_code == 202
            mid = uuid.UUID(up.json()["id"])
            with factory() as db:
                mat = db.get(Material, mid)
                if mat and mat.status == "uploaded":
                    IngestionWorkflow(
                        session_factory=factory,
                        embedder=FakeEmbedder(dim=cfg.embedding_dim),
                        vector_store=get_vector_store(cfg),
                        settings=cfg,
                    ).run(mid)

            # 2. Verify extracted meaningful topic
            topics = client.get(f"/api/v1/courses/{cid}/topics").json()["items"]
            sync_topic = next(t for t in topics if "synchronization" in t["title"].lower())
            tid = sync_topic["id"]

            # 3. Initial Phase A recommendation
            rec1 = client.post(
                f"/api/v1/courses/{cid}/recommendations/refresh",
                headers=_WEB_HEADERS,
            )
            assert rec1.status_code == 201
            assert any(r["topic_id"] == tid for r in rec1.json()["items"])

            # 4. Study with Study Partner on this topic
            conv = client.post(
                f"/api/v1/courses/{cid}/conversations",
                json={"topic_id": tid, "title": "Sync study"},
                headers=_WEB_HEADERS,
            )
            assert conv.status_code == 201
            msg = client.post(
                f"/api/v1/conversations/{conv.json()['id']}/messages",
                json={"content": "Explain semaphores and race conditions.", "mode": "qa"},
                headers=_WEB_HEADERS,
            )
            assert msg.status_code == 201

            # 5. Generate & submit quiz on this topic
            qz = client.post(
                f"/api/v1/courses/{cid}/quizzes",
                json={"topic_id": tid, "question_count": 3, "difficulty": "medium"},
                headers=_WEB_HEADERS,
            )
            assert qz.status_code == 202
            quiz_id = qz.json()["id"]
            quiz_data = client.get(f"/api/v1/quizzes/{quiz_id}").json()
            assert quiz_data["status"] == "ready"
            att = client.post(
                f"/api/v1/quizzes/{quiz_id}/attempts",
                headers=_WEB_HEADERS,
            )
            assert att.status_code == 201
            answers = [
                {"question_id": q["id"], "selected_index": 0, "time_taken_seconds": 10}
                for q in quiz_data["questions"]
            ]
            sub = client.post(
                f"/api/v1/attempts/{att.json()['id']}/submit",
                json={"answers": answers},
                headers=_WEB_HEADERS,
            )
            assert sub.status_code == 200

            # 6. Analytics reflects quiz mastery for the exact same topic_id
            an_topics = client.get(f"/api/v1/courses/{cid}/analytics/topics").json()
            assert any(t["topic_id"] == tid and t["attempts_count"] >= 3 for t in an_topics)

            # 7. Configure availability, generate global timetable, complete session
            client.put(
                "/api/v1/availability/weekly",
                json={
                    "rules": [
                        {"weekday": d, "start_time": "18:00:00", "end_time": "20:00:00"}
                        for d in range(7)
                    ]
                },
                headers=_WEB_HEADERS,
            )
            gen = client.post(
                "/api/v1/global-planner/generate",
                json={
                    "start_date": today.isoformat(),
                    "end_date": (today + timedelta(days=5)).isoformat(),
                },
                headers=_WEB_HEADERS,
            )
            assert gen.status_code == 200
            sessions = [s for s in gen.json()["sessions"] if s["course_id"] == cid]
            assert any(s["topic_id"] == tid for s in sessions)
            first_sid = next(s["id"] for s in sessions if s["topic_id"] == tid)
            assert (
                client.patch(
                    f"/api/v1/global-planner/sessions/{first_sid}",
                    json={"status": "completed"},
                    headers=_WEB_HEADERS,
                ).status_code
                == 200
            )

            # 8. Refresh adaptive recommendations -> reflects Study Partner & completed session
            rec2 = client.post(
                f"/api/v1/courses/{cid}/recommendations/refresh",
                headers=_WEB_HEADERS,
            )
            assert rec2.status_code == 201
            rec_item = next(r for r in rec2.json()["items"] if r["topic_id"] == tid)
            assert rec_item["score_components"]["study_partner_questions"] >= 1.0
            assert rec_item["score_components"]["completed_tasks"] >= 1.0
    finally:
        with factory() as db:
            if course_id is not None:
                c = db.get(Course, course_id)
                if c is not None:
                    db.delete(c)
            single = db.query(User).filter(User.email == cfg.single_user_email).first()
            if single is not None:
                db.query(UserAvailabilityRule).filter(
                    UserAvailabilityRule.user_id == single.id
                ).delete()
                db.query(UserPlannerPreference).filter(
                    UserPlannerPreference.user_id == single.id
                ).delete()
            db.commit()
        engine.dispose()
