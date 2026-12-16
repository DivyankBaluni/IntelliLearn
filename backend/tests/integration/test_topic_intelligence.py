"""Stage 2 integration tests: intelligent ingestion, chunk topic links, merge, review."""

from __future__ import annotations

import uuid
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.main import create_app
from app.modules.courses.models import Course
from app.modules.materials.models import DocumentChunk, Material
from app.modules.topics.models import Topic
from app.rag.embedder import FakeEmbedder
from app.rag.ingestion import IngestionWorkflow, reclassify_general_materials
from app.rag.runtime import get_vector_store

_WEB_HEADERS = {"X-IntelliLearn-Client": "web"}


def _make_structured_pdf(path: Path, pages_content: list[str]) -> Path:
    doc = pymupdf.open()
    for text in pages_content:
        page = doc.new_page()
        y = 60
        for block in text.split("\n\n"):
            page.insert_text((50, y), block)
            y += 24 * (block.count("\n") + 2)
    doc.save(path)
    doc.close()
    return path


def test_ingestion_extracts_topics_deduplicates_and_allows_merge(
    test_settings: Settings, tmp_path: Path
) -> None:
    cfg = test_settings.model_copy(update={"data_dir": tmp_path})
    engine = create_engine(cfg.database_url, pool_pre_ping=True, future=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    course_id: uuid.UUID | None = None

    pdf1 = _make_structured_pdf(
        tmp_path / "os_part1.pdf",
        [
            (
                "1. Process Management\n\n"
                "An operating system creates, schedules, and terminates processes.\n"
                "Definition: A process is an active program in execution with memory and state.\n"
                "Process control block stores registers, program counter, and scheduling info.\n"
                "Context switching saves and restores process state across CPU time slices.\n\n"
                "1.1 CPU Scheduling\n\n"
                "CPU scheduling selects which ready process runs next on the processor.\n"
                "Algorithms include FCFS, SJF, and Round Robin scheduling for fairness.\n"
                "Example: Round Robin uses a fixed time quantum to prevent starvation.\n"
            ),
            (
                "2. Memory Management\n\n"
                "Memory management allocates physical RAM frames and tracks address spaces.\n"
                "Paging divides logical memory into fixed-size pages and frames.\n"
                "Virtual memory uses page tables and TLB hardware for fast translation.\n"
            ),
        ],
    )
    pdf2 = _make_structured_pdf(
        tmp_path / "os_part2.pdf",
        [
            (
                "CPU Scheduling\n\n"
                "Advanced CPU scheduling compares turnaround time, waiting time, and response.\n"
                "Priority scheduling can cause starvation, solved by aging techniques.\n"
                "Multilevel feedback queues adaptively move processes across priority queues.\n"
                "Preemptive shortest remaining time first minimizes average waiting time.\n\n"
                "Virtual Paging\n\n"
                "Page replacement policies such as LRU and FIFO handle page faults efficiently.\n"
                "Belady anomaly occurs in FIFO when adding frames increases page faults.\n"
                "Working set models track active pages to prevent thrashing in systems.\n"
            )
        ],
    )

    try:
        app = create_app(cfg)
        app.dependency_overrides[get_settings] = lambda: cfg

        def _override_db():
            with factory() as db:
                yield db

        app.dependency_overrides[get_db] = _override_db

        with TestClient(app, base_url="http://127.0.0.1") as client:
            cid = client.post(
                "/api/v1/courses",
                json={"title": f"OS-Stage2-{uuid.uuid4()}"},
                headers=_WEB_HEADERS,
            ).json()["id"]
            course_id = uuid.UUID(cid)

            for p in (pdf1, pdf2):
                with p.open("rb") as fh:
                    up = client.post(
                        f"/api/v1/courses/{cid}/materials",
                        files={"file": (p.name, fh, "application/pdf")},
                        headers=_WEB_HEADERS,
                    )
                assert up.status_code == 202
                mid = uuid.UUID(up.json()["id"])
                with factory() as db:
                    mat = db.get(Material, mid)
                    assert mat is not None
                    if mat.status == "uploaded":
                        IngestionWorkflow(
                            session_factory=factory,
                            embedder=FakeEmbedder(dim=cfg.embedding_dim),
                            vector_store=get_vector_store(cfg),
                            settings=cfg,
                        ).run(mid)
                assert client.get(f"/api/v1/materials/{mid}").json()["status"] == "ready"

            topics_res = client.get(f"/api/v1/courses/{cid}/topics").json()["items"]
            non_default = [t for t in topics_res if not t["is_default"]]
            assert len(non_default) >= 3
            # CPU Scheduling appeared in both PDFs and should be consolidated (not duplicated)
            cpu_matches = [t for t in non_default if "cpu scheduling" in t["title"].lower()]
            assert len(cpu_matches) == 1
            assert len(cpu_matches[0]["source_pages"]) == 2

            # Chunks are linked to extracted topics
            with factory() as db:
                chunks = list(
                    db.execute(select(DocumentChunk).where(DocumentChunk.course_id == course_id))
                    .scalars()
                    .all()
                )
                assert len(chunks) > 0
                assert all(ch.topic_id is not None for ch in chunks)

            # User review/correction on a topic
            target_t = cpu_matches[0]
            patched = client.patch(
                f"/api/v1/topics/{target_t['id']}",
                json={
                    "complexity": "high",
                    "estimated_minutes": 75,
                    "classification_status": "user_confirmed",
                },
                headers=_WEB_HEADERS,
            )
            assert patched.status_code == 200
            assert patched.json()["complexity"] == "high"
            assert patched.json()["classification_status"] == "user_confirmed"

            # Merge another topic into target_t
            other_t = next(
                t
                for t in non_default
                if t["id"] != target_t["id"] and "virtual" in t["title"].lower()
            )
            merged = client.post(
                f"/api/v1/topics/{target_t['id']}/merge",
                json={"source_topic_id": other_t["id"]},
                headers=_WEB_HEADERS,
            )
            assert merged.status_code == 200
            with factory() as db:
                assert db.get(Topic, uuid.UUID(other_t["id"])) is None

            # Multi-topic PDF secondary topic works in Study Partner, Quizzes, and Analytics
            mem_t = next(t for t in non_default if "memory management" in t["title"].lower())
            assert mem_t["has_ready_content"] is True
            no_def = client.get(f"/api/v1/courses/{cid}/topics?include_default=false").json()[
                "items"
            ]
            assert all(t["title"].lower() != "general" for t in no_def)
            an_topics = client.get(f"/api/v1/courses/{cid}/analytics/topics").json()
            assert all(t["title"].lower() != "general" for t in an_topics)

            conv = client.post(
                f"/api/v1/courses/{cid}/conversations",
                json={"topic_id": mem_t["id"], "title": "Memory Q&A"},
                headers=_WEB_HEADERS,
            ).json()
            sp_msg = client.post(
                f"/api/v1/conversations/{conv['id']}/messages",
                json={"content": "Explain paging and TLB hardware.", "mode": "qa"},
                headers=_WEB_HEADERS,
            )
            assert sp_msg.status_code == 201
            assert len(sp_msg.json()["assistant_message"]["sources"]) >= 1

            qz = client.post(
                f"/api/v1/courses/{cid}/quizzes",
                json={"topic_id": mem_t["id"], "num_questions": 2, "difficulty": "easy"},
                headers=_WEB_HEADERS,
            )
            assert qz.status_code == 202
    finally:
        if course_id is not None:
            with factory() as db:
                c = db.get(Course, course_id)
                if c is not None:
                    db.delete(c)
                    db.commit()
        engine.dispose()


def test_reclassify_general_materials_preserves_id_and_migrates_chunks(
    test_settings: Settings, tmp_path: Path
) -> None:
    cfg = test_settings.model_copy(update={"data_dir": tmp_path})
    engine = create_engine(cfg.database_url, pool_pre_ping=True, future=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    course_id: uuid.UUID | None = None

    pdf = _make_structured_pdf(
        tmp_path / "legacy_general.pdf",
        [
            (
                "1. File Systems\n\n"
                "File systems organize persistent storage into directories and data blocks.\n"
                "Definition: An inode stores file metadata and block pointers on disk.\n"
                "Journaling file systems record metadata updates in a log before committing.\n"
                "Allocation strategies include contiguous, linked, and indexed allocation.\n"
                "Directory structures map human-readable file names to inode numbers.\n"
            )
        ],
    )
    try:
        app = create_app(cfg)
        app.dependency_overrides[get_settings] = lambda: cfg

        def _override_db():
            with factory() as db:
                yield db

        app.dependency_overrides[get_db] = _override_db

        with TestClient(app, base_url="http://127.0.0.1") as client:
            cid = client.post(
                "/api/v1/courses",
                json={"title": f"Legacy-OS-{uuid.uuid4()}"},
                headers=_WEB_HEADERS,
            ).json()["id"]
            course_id = uuid.UUID(cid)
            with pdf.open("rb") as fh:
                up = client.post(
                    f"/api/v1/courses/{cid}/materials",
                    files={"file": ("legacy_general.pdf", fh, "application/pdf")},
                    headers=_WEB_HEADERS,
                )
            assert up.status_code == 202
            mid = uuid.UUID(up.json()["id"])

            with factory() as db:
                mat = db.get(Material, mid)
                assert mat is not None
                if mat.status == "uploaded":
                    IngestionWorkflow(
                        session_factory=factory,
                        embedder=FakeEmbedder(dim=cfg.embedding_dim),
                        vector_store=get_vector_store(cfg),
                        settings=cfg,
                    ).run(mid)
                # Simulate pre-Stage-2 state where material & chunks were left on default General
                default_topic = db.execute(
                    select(Topic).where(Topic.course_id == course_id, Topic.is_default.is_(True))
                ).scalar_one()
                mat = db.get(Material, mid)
                assert mat is not None
                mat.topic_id = default_topic.id
                for ch in db.execute(
                    select(DocumentChunk).where(DocumentChunk.material_id == mid)
                ).scalars():
                    ch.topic_id = None
                db.commit()

                migrated = reclassify_general_materials(db, settings=cfg, course_id=course_id)
                assert migrated == 1
                db.refresh(mat)
                assert mat.id == mid
                assert mat.topic_id != default_topic.id
                assigned_topic = db.get(Topic, mat.topic_id)
                assert assigned_topic is not None
                assert "file systems" in assigned_topic.title.lower()
    finally:
        if course_id is not None:
            with factory() as db:
                c = db.get(Course, course_id)
                if c is not None:
                    db.delete(c)
                    db.commit()
        engine.dispose()
