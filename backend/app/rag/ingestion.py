"""IngestionWorkflow: extract -> clean -> chunk -> embed -> index with recovery (docs/05 §5.1)."""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import MaterialErrorCode, MaterialStatus, ProcessingStage
from app.core.logging import get_logger
from app.modules.courses.models import Course
from app.modules.materials.models import DocumentChunk, Material
from app.rag.chunking import chunk_pages
from app.rag.cleaning import clean_pages
from app.rag.embedder import Embedder, EmbedderError
from app.rag.extraction import ExtractionError, extract_pdf_in_subprocess
from app.rag.vector_store import FaissVectorStore, VectorStoreError

logger = get_logger(__name__)

# Max concurrent ingestion tasks = 1 (docs/07 §7.5)
_INGESTION_SEMAPHORE = threading.Semaphore(1)
_MIN_DOCUMENT_WORDS = 50


class _IngestionError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _safe_error_message(code: str, fallback: str) -> str:
    messages = {
        MaterialErrorCode.NO_EXTRACTABLE_TEXT.value: "No readable text found (scanned PDF?).",
        MaterialErrorCode.PDF_ENCRYPTED.value: (
            "Encrypted or password-protected PDFs are not supported."
        ),
        MaterialErrorCode.PDF_CORRUPT.value: "Uploaded PDF is corrupt or unreadable.",
        MaterialErrorCode.PDF_TOO_MANY_PAGES.value: "PDF exceeds maximum allowed page count.",
        MaterialErrorCode.EXTRACTION_TIMEOUT.value: "PDF text extraction timed out.",
        MaterialErrorCode.EMBEDDING_UNAVAILABLE.value: "Embedding model is currently unavailable.",
        MaterialErrorCode.INDEX_WRITE_FAILED.value: "Failed to update vector index.",
        MaterialErrorCode.INTERNAL_ERROR.value: "Internal error during material processing.",
    }
    return messages.get(code, fallback)


def sweep_stuck_materials(db: Session, *, stale_minutes: int = 0) -> list[uuid.UUID]:
    """Reset stuck `processing` materials back to `uploaded` for re-queuing on startup."""
    stmt = select(Material).where(Material.status == MaterialStatus.PROCESSING.value)
    if stale_minutes > 0:
        cutoff = datetime.now(UTC) - timedelta(minutes=stale_minutes)
        stmt = stmt.where(
            (Material.processing_started_at.is_(None)) | (Material.processing_started_at < cutoff)
        )

    stuck = list(db.execute(stmt).scalars().all())
    if not stuck:
        return []

    ids: list[uuid.UUID] = []
    for mat in stuck:
        mat.status = MaterialStatus.UPLOADED.value
        mat.processing_stage = None
        ids.append(mat.id)
    db.commit()
    logger.warning("startup_sweep_requeued_materials", count=len(ids))
    return ids


class IngestionWorkflow:
    """Orchestrates PDF extraction, cleaning, chunking, embedding, and FAISS indexing."""

    def __init__(
        self,
        *,
        session_factory: Callable[[], Session],
        embedder: Embedder,
        vector_store: FaissVectorStore,
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._embedder = embedder
        self._vector_store = vector_store
        self._settings = settings

    def _resolve_pdf_path(self, storage_path: str) -> Path:
        base = self._settings.resolved_data_dir.resolve()
        target = (base / storage_path).resolve()
        if base not in target.parents or not target.is_file():
            raise _IngestionError(
                MaterialErrorCode.PDF_CORRUPT.value,
                "Stored PDF file is missing or unreadable.",
            )
        return target

    def run(self, material_id: uuid.UUID) -> str | None:
        """Run ingestion for one `uploaded` material; returns final status or None if skipped."""
        with _INGESTION_SEMAPHORE:
            return self._run_locked(material_id)

    def _run_locked(self, material_id: uuid.UUID) -> str | None:
        inserted_vector_ids: list[int] = []
        course_key: tuple[uuid.UUID, uuid.UUID] | None = None

        with self._session_factory() as db:
            claimed = db.execute(
                update(Material)
                .where(
                    Material.id == material_id,
                    Material.status == MaterialStatus.UPLOADED.value,
                )
                .values(
                    status=MaterialStatus.PROCESSING.value,
                    processing_stage=ProcessingStage.EXTRACTING.value,
                    processing_started_at=datetime.now(UTC),
                    error_code=None,
                    error_message=None,
                )
                .returning(Material.id)
            ).scalar_one_or_none()

            if claimed is None:
                db.rollback()
                return None
            db.commit()

            material = db.get(Material, material_id)
            if material is None:
                return None
            course = db.get(Course, material.course_id)
            if course is None:
                return None
            course_key = (course.owner_id, course.id)

            try:
                # Clear any pre-existing chunks/vectors (e.g., on reprocess)
                old_vids = list(
                    db.execute(
                        select(DocumentChunk.vector_id).where(
                            DocumentChunk.material_id == material_id
                        )
                    )
                    .scalars()
                    .all()
                )
                if old_vids:
                    db.execute(
                        delete(DocumentChunk).where(DocumentChunk.material_id == material_id)
                    )
                    material.chunk_count = 0
                    db.commit()
                    self._vector_store.remove(course_key, old_vids)

                # Stage 1: Extract & Clean
                pdf_path = self._resolve_pdf_path(material.storage_path)
                extracted = extract_pdf_in_subprocess(
                    pdf_path,
                    max_pages=self._settings.max_pdf_pages,
                    timeout_seconds=self._settings.pdf_extraction_timeout_seconds,
                )
                cleaned = clean_pages(extracted.pages)
                if cleaned.total_words < _MIN_DOCUMENT_WORDS:
                    raise _IngestionError(
                        MaterialErrorCode.NO_EXTRACTABLE_TEXT.value,
                        "No readable text found (scanned PDF?).",
                    )

                # Stage 2: Chunking + DB insert (assigns identity vector_ids)
                material.processing_stage = ProcessingStage.CHUNKING.value
                db.commit()

                chunks = chunk_pages(
                    cleaned.pages,
                    target_words=self._settings.chunk_target_words,
                    max_words=self._settings.chunk_max_words,
                    overlap_words=self._settings.chunk_overlap_words,
                )
                if not chunks:
                    raise _IngestionError(
                        MaterialErrorCode.NO_EXTRACTABLE_TEXT.value,
                        "No readable text found (scanned PDF?).",
                    )

                chunk_rows = [
                    DocumentChunk(
                        material_id=material.id,
                        course_id=material.course_id,
                        chunk_index=ch.index,
                        content=ch.content,
                        word_count=ch.word_count,
                        page_start=ch.page_start,
                        page_end=ch.page_end,
                        embedding_model=self._embedder.model_name,
                    )
                    for ch in chunks
                ]
                db.add_all(chunk_rows)
                db.flush()
                inserted_vector_ids = [int(row.vector_id) for row in chunk_rows]
                db.commit()

                # Stage 3: Embedding
                material.processing_stage = ProcessingStage.EMBEDDING.value
                db.commit()
                vectors = self._embedder.embed([ch.content for ch in chunks])

                # Stage 4: Indexing
                material.processing_stage = ProcessingStage.INDEXING.value
                db.commit()
                self._vector_store.add(course_key, inserted_vector_ids, vectors)

                # Stage 5: Mark ready
                material.status = MaterialStatus.READY.value
                material.processing_stage = None
                material.error_code = None
                material.error_message = None
                material.page_count = extracted.page_count
                material.word_count = cleaned.total_words
                material.chunk_count = len(chunks)
                material.embedding_model = self._embedder.model_name
                material.processed_at = datetime.now(UTC)
                db.commit()
                logger.info(
                    "material_ingestion_ready",
                    material_id=str(material.id),
                    course_id=str(material.course_id),
                    chunks=len(chunks),
                    words=cleaned.total_words,
                )
                return MaterialStatus.READY.value

            except (
                _IngestionError,
                ExtractionError,
                EmbedderError,
                VectorStoreError,
            ) as exc:
                db.rollback()
                err_code = exc.code
                err_msg = _safe_error_message(err_code, exc.message)
                self._cleanup_failed_material(
                    db,
                    material_id=material_id,
                    course_key=course_key,
                    vector_ids=inserted_vector_ids,
                    error_code=err_code,
                    error_message=err_msg,
                )
                return MaterialStatus.FAILED.value

            except Exception:
                db.rollback()
                logger.exception(
                    "material_ingestion_unexpected_error", material_id=str(material_id)
                )
                self._cleanup_failed_material(
                    db,
                    material_id=material_id,
                    course_key=course_key,
                    vector_ids=inserted_vector_ids,
                    error_code=MaterialErrorCode.INTERNAL_ERROR.value,
                    error_message=_safe_error_message(
                        MaterialErrorCode.INTERNAL_ERROR.value,
                        "Internal error during material processing.",
                    ),
                )
                return MaterialStatus.FAILED.value

    def _cleanup_failed_material(
        self,
        db: Session,
        *,
        material_id: uuid.UUID,
        course_key: tuple[uuid.UUID, uuid.UUID] | None,
        vector_ids: list[int],
        error_code: str,
        error_message: str,
    ) -> None:
        try:
            existing_vids = list(
                db.execute(
                    select(DocumentChunk.vector_id).where(DocumentChunk.material_id == material_id)
                )
                .scalars()
                .all()
            )
            all_vids = list({*vector_ids, *(int(v) for v in existing_vids)})
            db.execute(delete(DocumentChunk).where(DocumentChunk.material_id == material_id))
            mat = db.get(Material, material_id)
            if mat is not None:
                mat.status = MaterialStatus.FAILED.value
                mat.processing_stage = None
                mat.error_code = error_code
                mat.error_message = error_message
                mat.chunk_count = 0
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("material_failure_cleanup_db_error", material_id=str(material_id))
            all_vids = vector_ids

        if course_key is not None and all_vids:
            try:
                self._vector_store.remove(course_key, all_vids)
            except Exception:
                logger.warning(
                    "material_failure_cleanup_vector_error",
                    material_id=str(material_id),
                )
