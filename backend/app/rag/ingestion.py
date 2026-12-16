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
from app.modules.topics.models import Topic, TopicPrerequisite
from app.rag.chunking import chunk_pages
from app.rag.cleaning import CleanedPage, clean_pages
from app.rag.embedder import Embedder, EmbedderError
from app.rag.extraction import ExtractionError, extract_pdf_in_subprocess
from app.rag.topic_classifier import (
    ClassifiedTopic,
    classify_document_topics,
    normalize_topic_key,
    topic_similarity,
)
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

                # Stage 2b: Intelligent topic classification & provenance linking
                material.processing_stage = ProcessingStage.CLASSIFYING.value
                db.commit()
                self._classify_and_link_topics(
                    db,
                    material=material,
                    course_title=course.title,
                    cleaned_pages=cleaned.pages,
                    chunk_rows=chunk_rows,
                )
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

    def _classify_and_link_topics(
        self,
        db: Session,
        *,
        material: Material,
        course_title: str,
        cleaned_pages: list[CleanedPage],
        chunk_rows: list[DocumentChunk],
    ) -> None:
        from app.ai.llm.base import LLMNotConfigured
        from app.ai.llm.factory import get_llm_provider

        llm_provider = None
        if self._settings.llm_configured:
            try:
                llm_provider = get_llm_provider(self._settings)
            except LLMNotConfigured:
                llm_provider = None

        classified: list[ClassifiedTopic] = classify_document_topics(
            cleaned_pages,
            course_title=course_title,
            material_title=material.title,
            llm_provider=llm_provider,
            llm_provider_name=self._settings.llm_provider,
        )
        if not classified:
            material.classification_summary = {
                "status": "needs_review",
                "topics_created": 0,
                "topics_merged": 0,
                "reason": (
                    "No clear section headings or dominant domain concepts could be "
                    "extracted automatically from this PDF."
                ),
                "requires_manual_assignment": True,
                "topic_titles": [],
                "topic_ids": [],
            }
            return

        existing_topics = list(
            db.execute(select(Topic).where(Topic.course_id == material.course_id)).scalars().all()
        )
        non_default_topics = [t for t in existing_topics if not t.is_default]
        by_norm: dict[str, Topic] = {
            normalize_topic_key(t.title): t
            for t in non_default_topics
            if normalize_topic_key(t.title)
        }
        next_pos = max((t.position for t in existing_topics), default=0) + 1

        topics_created = 0
        topics_merged = 0
        resolved_by_title: dict[str, Topic] = {}
        topic_pages_map: list[tuple[Topic, set[int]]] = []

        # First pass: create/merge topics (roots first, then subtopics)
        ordered_classified = sorted(classified, key=lambda c: 0 if c.parent_title is None else 1)
        for ct in ordered_classified:
            norm = normalize_topic_key(ct.title)
            matched: Topic | None = by_norm.get(norm)
            if matched is None:
                for candidate in non_default_topics:
                    if topic_similarity(ct.title, candidate.title) >= 0.75:
                        matched = candidate
                        break

            prov_entry: dict[str, object] = {
                "material_id": str(material.id),
                "material_title": material.title,
                "pages": list(ct.pages),
                "snippet": ct.snippet,
            }

            if matched is not None:
                topics_merged += 1
                existing_pages = list(matched.source_pages or [])
                existing_pages = [
                    p for p in existing_pages if p.get("material_id") != str(material.id)
                ]
                existing_pages.append(prov_entry)
                matched.source_pages = existing_pages
                merged_concepts = list(
                    dict.fromkeys([*(matched.key_concepts or []), *ct.key_concepts])
                )[:10]
                matched.key_concepts = merged_concepts
                if ct.importance_score > matched.importance_score:
                    matched.importance_score = ct.importance_score
                    matched.material_exam_evidence = ct.material_exam_evidence
                topic_obj = matched
            else:
                parent_id: uuid.UUID | None = None
                if ct.parent_title:
                    p_key = normalize_topic_key(ct.parent_title)
                    p_obj = resolved_by_title.get(ct.parent_title) or by_norm.get(p_key)
                    if p_obj is not None:
                        parent_id = p_obj.id

                topic_obj = Topic(
                    course_id=material.course_id,
                    parent_topic_id=parent_id,
                    title=ct.title[:200],
                    description=ct.description,
                    position=next_pos,
                    is_default=False,
                    complexity=ct.complexity,
                    importance_score=ct.importance_score,
                    estimated_minutes=ct.estimated_minutes,
                    classification_confidence=ct.confidence,
                    classification_status=ct.classification_status,
                    key_concepts=list(ct.key_concepts),
                    source_pages=[prov_entry],
                    material_exam_evidence=ct.material_exam_evidence,
                )
                db.add(topic_obj)
                db.flush()
                next_pos += 1
                topics_created += 1
                non_default_topics.append(topic_obj)
                if norm:
                    by_norm[norm] = topic_obj

            resolved_by_title[ct.title] = topic_obj
            topic_pages_map.append((topic_obj, set(ct.pages)))

        # Second pass: prerequisite edges (best-effort, acyclic)
        existing_edges = {
            (row[0], row[1])
            for row in db.execute(
                select(TopicPrerequisite.topic_id, TopicPrerequisite.prerequisite_topic_id)
                .join(Topic, Topic.id == TopicPrerequisite.topic_id)
                .where(Topic.course_id == material.course_id)
            ).all()
        }
        for ct in ordered_classified:
            t_obj = resolved_by_title.get(ct.title)
            if t_obj is None:
                continue
            for p_title in ct.prerequisite_titles:
                p_obj = resolved_by_title.get(p_title) or by_norm.get(normalize_topic_key(p_title))
                if (
                    p_obj is not None
                    and p_obj.id != t_obj.id
                    and (t_obj.id, p_obj.id) not in existing_edges
                    and (p_obj.id, t_obj.id) not in existing_edges
                ):
                    db.add(TopicPrerequisite(topic_id=t_obj.id, prerequisite_topic_id=p_obj.id))
                    existing_edges.add((t_obj.id, p_obj.id))

        # Third pass: assign chunk.topic_id by page overlap
        primary_topic = topic_pages_map[0][0]
        for ch_row in chunk_rows:
            ch_pages = set(range(ch_row.page_start, ch_row.page_end + 1))
            best_topic = primary_topic
            best_overlap = 0
            for t_obj, t_pages in topic_pages_map:
                overlap = len(ch_pages & t_pages)
                if overlap > best_overlap:
                    best_overlap = overlap
                    best_topic = t_obj
            ch_row.topic_id = best_topic.id

        # Move default General materials to primary topic; preserve provenance on explicit topics.
        current_topic = db.get(Topic, material.topic_id)
        if current_topic is not None and current_topic.is_default:
            material.topic_id = primary_topic.id
        elif current_topic is not None and not any(
            t.id == current_topic.id for t, _ in topic_pages_map
        ):
            manual_prov: dict[str, object] = {
                "material_id": str(material.id),
                "material_title": material.title,
                "pages": sorted({p for ct in classified for p in ct.pages}) or [1],
                "snippet": classified[0].snippet,
            }
            manual_pages: list[dict[str, object]] = [
                p
                for p in list(current_topic.source_pages or [])
                if p.get("material_id") != str(material.id)
            ]
            manual_pages.append(manual_prov)
            current_topic.source_pages = manual_pages

        unique_topics = list({t.id: t for t, _ in topic_pages_map}.values())
        needs_review_count = sum(
            1 for t in unique_topics if t.classification_status == "needs_review"
        )
        material.classification_summary = {
            "status": "needs_review" if needs_review_count == len(unique_topics) else "completed",
            "topics_created": topics_created,
            "topics_merged": topics_merged,
            "primary_topic_id": str(primary_topic.id),
            "primary_topic_title": primary_topic.title,
            "topic_ids": [str(t.id) for t in unique_topics],
            "topic_titles": [t.title for t in unique_topics],
            "requires_manual_assignment": False,
            "reason": (
                "Topics were inferred from text without clear headings; please review."
                if needs_review_count == len(unique_topics)
                else None
            ),
        }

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


def reclassify_general_materials(
    db: Session,
    *,
    settings: Settings,
    course_id: uuid.UUID | None = None,
) -> int:
    """Reclassify ready materials still assigned to a default 'General' topic from chunks.

    Preserves material IDs, document chunks, quiz history, mastery rows, conversations,
    and study tasks while linking meaningful topics when document content supports it.
    """
    stmt = (
        select(Material, Course, Topic)
        .join(Course, Course.id == Material.course_id)
        .join(Topic, Topic.id == Material.topic_id)
        .where(
            Material.status == MaterialStatus.READY.value,
            Topic.is_default.is_(True),
        )
    )
    if course_id is not None:
        stmt = stmt.where(Material.course_id == course_id)

    rows = db.execute(stmt).all()
    if not rows:
        return 0

    from app.rag.runtime import get_embedder, get_vector_store

    wf = IngestionWorkflow(
        session_factory=lambda: db,
        embedder=get_embedder(settings),
        vector_store=get_vector_store(settings),
        settings=settings,
    )
    reclassified = 0
    for mat, course, default_topic in rows:
        if default_topic.title.strip().lower() != "general":
            continue
        chunk_rows = list(
            db.execute(
                select(DocumentChunk)
                .where(DocumentChunk.material_id == mat.id)
                .order_by(DocumentChunk.chunk_index.asc())
            )
            .scalars()
            .all()
        )
        if not chunk_rows:
            continue
        pages_by_no: dict[int, list[str]] = {}
        for ch in chunk_rows:
            pages_by_no.setdefault(ch.page_start, []).append(ch.content)
        reconstructed = [
            CleanedPage(
                page_no=pno,
                text="\n".join(texts),
                word_count=sum(len(t.split()) for t in texts),
                is_empty=False,
            )
            for pno, texts in sorted(pages_by_no.items())
        ]
        prev_topic_id = mat.topic_id
        wf._classify_and_link_topics(
            db,
            material=mat,
            course_title=course.title,
            cleaned_pages=reconstructed,
            chunk_rows=chunk_rows,
        )
        if mat.topic_id != prev_topic_id:
            reclassified += 1
    db.commit()
    return reclassified
