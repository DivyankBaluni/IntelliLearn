"""Integration and API tests for T-204: IngestionWorkflow, MAT-6, MAT-8, and recovery."""

import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.enums import MaterialErrorCode, MaterialStatus
from app.main import create_app
from app.modules.courses.models import Course
from app.modules.materials.models import DocumentChunk, Material
from app.rag.embedder import EmbedderError, FakeEmbedder
from app.rag.extraction import ExtractionError
from app.rag.ingestion import IngestionWorkflow, sweep_stuck_materials
from app.rag.runtime import get_vector_store
from tests.fixtures.pdf_factory import make_image_only_pdf, make_simple_10p_pdf

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.check_index import check_index_consistency  # noqa: E402

_WEB_HEADERS = {"X-IntelliLearn-Client": "web"}


def _make_session_factory(test_settings: Settings) -> tuple[sessionmaker[Session], object]:
    engine = create_engine(test_settings.database_url, pool_pre_ping=True, future=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return factory, engine


def _cleanup_course(factory: sessionmaker[Session], course_id: uuid.UUID) -> None:
    with factory() as db:
        course = db.get(Course, course_id)
        if course is not None:
            db.delete(course)
            db.commit()


def test_ingestion_full_lifecycle_reprocess_chunks_delete_and_sweep(
    test_settings: Settings, tmp_path: Path
) -> None:
    """AC-MAT-1, AC-MAT-6, MAT-6, MAT-8, and startup sweep with real Postgres commits."""
    cfg = test_settings.model_copy(update={"data_dir": tmp_path})
    factory, engine = _make_session_factory(cfg)
    pdf_path = make_simple_10p_pdf(tmp_path / "source_10p.pdf")
    course_id: uuid.UUID | None = None

    try:
        app = create_app(cfg)
        app.dependency_overrides[get_settings] = lambda: cfg

        def _override_db():
            with factory() as db:
                yield db

        app.dependency_overrides[get_db] = _override_db

        with TestClient(app, base_url="http://127.0.0.1") as client:
            c_res = client.post(
                "/api/v1/courses",
                json={"title": f"Ingest-{uuid.uuid4()}"},
                headers=_WEB_HEADERS,
            )
            assert c_res.status_code == 201
            course_id = uuid.UUID(c_res.json()["id"])

            with pdf_path.open("rb") as fh:
                up = client.post(
                    f"/api/v1/courses/{course_id}/materials",
                    files={"file": ("os_notes.pdf", fh, "application/pdf")},
                    headers=_WEB_HEADERS,
                )
            assert up.status_code == 202
            mat_id = uuid.UUID(up.json()["id"])

            # Background task runs synchronously in TestClient using get_session_factory()
            # Run IngestionWorkflow explicitly against test factory to verify deterministic state
            # (or check if already ready if TEST_DATABASE_URL == get_settings().test_database_url)
            with factory() as db:
                mat = db.get(Material, mat_id)
                assert mat is not None
                if mat.status == MaterialStatus.UPLOADED.value:
                    wf = IngestionWorkflow(
                        session_factory=factory,
                        embedder=FakeEmbedder(dim=cfg.embedding_dim),
                        vector_store=get_vector_store(cfg),
                        settings=cfg,
                    )
                    wf.run(mat_id)

            # MAT-3: status is ready with counts
            mat_out = client.get(f"/api/v1/materials/{mat_id}").json()
            assert mat_out["status"] == "ready"
            assert mat_out["page_count"] == 10
            assert mat_out["chunk_count"] > 0
            assert mat_out["word_count"] >= 50

            # MAT-8: inspect chunks
            chunks_res = client.get(f"/api/v1/materials/{mat_id}/chunks?limit=50")
            assert chunks_res.status_code == 200
            chunks_body = chunks_res.json()
            assert chunks_body["total"] == mat_out["chunk_count"]
            assert [c["chunk_index"] for c in chunks_body["items"]] == list(
                range(chunks_body["total"])
            )

            # Index consistency clean for this course
            with factory() as db:
                issues = [
                    i
                    for i in check_index_consistency(db, get_vector_store(cfg))
                    if i.course_id == str(course_id)
                ]
                assert issues == []

            # MAT-6: reprocess ready material -> 202 -> no duplicate chunks
            rep = client.post(
                f"/api/v1/materials/{mat_id}/reprocess",
                headers=_WEB_HEADERS,
            )
            assert rep.status_code == 202
            with factory() as db:
                mat = db.get(Material, mat_id)
                assert mat is not None
                if mat.status == MaterialStatus.UPLOADED.value:
                    IngestionWorkflow(
                        session_factory=factory,
                        embedder=FakeEmbedder(dim=cfg.embedding_dim),
                        vector_store=get_vector_store(cfg),
                        settings=cfg,
                    ).run(mat_id)

            chunks_after_rep = client.get(f"/api/v1/materials/{mat_id}/chunks?limit=50").json()
            assert chunks_after_rep["total"] == chunks_body["total"]

            with factory() as db:
                issues = [
                    i
                    for i in check_index_consistency(db, get_vector_store(cfg))
                    if i.course_id == str(course_id)
                ]
                assert issues == []

                # Startup sweep: simulate stuck 'processing' row -> sweep -> re-run
                mat = db.get(Material, mat_id)
                assert mat is not None
                mat.status = MaterialStatus.PROCESSING.value
                db.commit()
                requeued = sweep_stuck_materials(db)
                assert mat_id in requeued

                # While processing, MAT-6 returns 409 material_busy
                mat.status = MaterialStatus.PROCESSING.value
                db.commit()
            busy_res = client.post(
                f"/api/v1/materials/{mat_id}/reprocess",
                headers=_WEB_HEADERS,
            )
            assert busy_res.status_code == 409
            assert busy_res.json()["error"]["code"] == "material_busy"

            with factory() as db:
                sweep_stuck_materials(db)
                IngestionWorkflow(
                    session_factory=factory,
                    embedder=FakeEmbedder(dim=cfg.embedding_dim),
                    vector_store=get_vector_store(cfg),
                    settings=cfg,
                ).run(mat_id)

            # MAT-5: delete removes DB rows, vectors, and file
            del_res = client.delete(f"/api/v1/materials/{mat_id}", headers=_WEB_HEADERS)
            assert del_res.status_code == 204
            with factory() as db:
                issues = [
                    i
                    for i in check_index_consistency(db, get_vector_store(cfg))
                    if i.course_id == str(course_id)
                ]
                assert issues == []
    finally:
        if course_id is not None:
            _cleanup_course(factory, course_id)
        engine.dispose()  # type: ignore[attr-defined]


def test_ingestion_failure_modes_clean_up_chunks_and_vectors(
    test_settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-MAT-5: image-only -> no_extractable_text; embedder/timeout failure cleans up."""
    cfg = test_settings.model_copy(update={"data_dir": tmp_path})
    factory, engine = _make_session_factory(cfg)
    img_pdf = make_image_only_pdf(tmp_path / "img.pdf", pages=2)
    text_pdf = make_simple_10p_pdf(tmp_path / "text.pdf")
    course_id: uuid.UUID | None = None

    try:
        # Prevent TestClient BackgroundTasks from running real ingestion before explicit wf.run()
        monkeypatch.setattr(
            "app.modules.materials.service.run_material_ingestion",
            lambda *args, **kwargs: None,
        )
        app = create_app(cfg)
        app.dependency_overrides[get_settings] = lambda: cfg

        def _override_db():
            with factory() as db:
                yield db

        app.dependency_overrides[get_db] = _override_db

        with TestClient(app, base_url="http://127.0.0.1") as client:
            c_res = client.post(
                "/api/v1/courses",
                json={"title": f"Fail-{uuid.uuid4()}"},
                headers=_WEB_HEADERS,
            )
            course_id = uuid.UUID(c_res.json()["id"])

            # 1. Image-only PDF -> no_extractable_text
            with img_pdf.open("rb") as fh:
                up1 = client.post(
                    f"/api/v1/courses/{course_id}/materials",
                    files={"file": ("scan.pdf", fh, "application/pdf")},
                    headers=_WEB_HEADERS,
                )
            m1 = uuid.UUID(up1.json()["id"])
            wf = IngestionWorkflow(
                session_factory=factory,
                embedder=FakeEmbedder(dim=cfg.embedding_dim),
                vector_store=get_vector_store(cfg),
                settings=cfg,
            )
            wf.run(m1)
            m1_out = client.get(f"/api/v1/materials/{m1}").json()
            assert m1_out["status"] == "failed"
            assert m1_out["error_code"] == MaterialErrorCode.NO_EXTRACTABLE_TEXT.value

            # 2. Embedder failure after chunks inserted -> rolls back chunks & vectors
            with text_pdf.open("rb") as fh:
                up2 = client.post(
                    f"/api/v1/courses/{course_id}/materials",
                    files={"file": ("good.pdf", fh, "application/pdf")},
                    headers=_WEB_HEADERS,
                )
            m2 = uuid.UUID(up2.json()["id"])

            class _FailingEmbedder(FakeEmbedder):
                def embed(self, texts: object) -> object:  # type: ignore[override]
                    raise EmbedderError("Model load failed.", code="embedding_unavailable")

            wf_fail_emb = IngestionWorkflow(
                session_factory=factory,
                embedder=_FailingEmbedder(dim=cfg.embedding_dim),
                vector_store=get_vector_store(cfg),
                settings=cfg,
            )
            wf_fail_emb.run(m2)
            m2_out = client.get(f"/api/v1/materials/{m2}").json()
            assert m2_out["status"] == "failed"
            assert m2_out["error_code"] == MaterialErrorCode.EMBEDDING_UNAVAILABLE.value
            assert m2_out["chunk_count"] == 0

            with factory() as db:
                orphan_chunks = db.execute(
                    select(DocumentChunk).where(DocumentChunk.material_id == m2)
                ).all()
                assert orphan_chunks == []
                issues = [
                    i
                    for i in check_index_consistency(db, get_vector_store(cfg))
                    if i.course_id == str(course_id)
                ]
                assert issues == []

            # 3. Extraction timeout -> extraction_timeout
            client.post(f"/api/v1/materials/{m2}/reprocess", headers=_WEB_HEADERS)

            def _raise_timeout(*args: object, **kwargs: object) -> object:
                raise ExtractionError("extraction_timeout", "PDF extraction timed out.")

            monkeypatch.setattr("app.rag.ingestion.extract_pdf_in_subprocess", _raise_timeout)
            wf.run(m2)
            m2_timeout = client.get(f"/api/v1/materials/{m2}").json()
            assert m2_timeout["status"] == "failed"
            assert m2_timeout["error_code"] == MaterialErrorCode.EXTRACTION_TIMEOUT.value
    finally:
        if course_id is not None:
            _cleanup_course(factory, course_id)
        engine.dispose()  # type: ignore[attr-defined]
