"""Materials service: upload validation, storage, ownership, CRUD, and download."""

import hashlib
import re
import unicodedata
import uuid
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.db import get_session_factory
from app.core.enums import EventType, MaterialStatus
from app.core.errors import (
    ConflictError,
    NotFoundError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
    ValidationFailedError,
)
from app.core.events import record_event
from app.core.pagination import PageOut
from app.modules.courses.models import Course
from app.modules.courses.service import get_owned_course
from app.modules.materials.models import DocumentChunk, Material
from app.modules.materials.pdf_probe import probe_pdf_in_subprocess
from app.modules.materials.schemas import DocumentChunkOut, MaterialOut, MaterialUpdate
from app.modules.topics.models import Topic
from app.modules.users.models import User
from app.rag.ingestion import IngestionWorkflow
from app.rag.runtime import get_embedder, get_vector_store

_CHUNK_BYTES = 65536
_PDF_MAGIC = b"%PDF-"
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")


def get_owned_material(db: Session, user: User, material_id: uuid.UUID) -> Material:
    """Return material if its course is owned by the user; raise NotFoundError (404) otherwise."""
    material = db.get(Material, material_id)
    if material is None:
        raise NotFoundError("Material not found.")
    get_owned_course(db, user, material.course_id)
    return material


def sanitize_filename(raw_name: str | None) -> str:
    """Sanitise uploaded filename for display only (never used in filesystem paths)."""
    name = unicodedata.normalize("NFC", raw_name or "upload.pdf")
    name = _CONTROL_CHARS_RE.sub("", name)
    name = name.replace("\\", "/").split("/")[-1].strip()
    if not name:
        name = "upload.pdf"
    return name[:255]


def _resolve_target_topic(
    db: Session,
    course_id: uuid.UUID,
    topic_id: uuid.UUID | None,
) -> Topic:
    if topic_id is None:
        topic = db.execute(
            select(Topic).where(Topic.course_id == course_id, Topic.is_default.is_(True))
        ).scalar_one_or_none()
        if topic is None:
            raise NotFoundError("Default topic not found.")
        return topic

    topic = db.get(Topic, topic_id)
    if topic is None or topic.course_id != course_id:
        raise NotFoundError("Topic not found.")
    return topic


def _safe_storage_path(settings: Settings, relative_path: str) -> Path:
    base = settings.resolved_data_dir.resolve()
    target = (base / relative_path).resolve()
    if base not in target.parents:
        raise NotFoundError("Material file not found.")
    return target


def register_upload(
    db: Session,
    user: User,
    course_id: uuid.UUID,
    *,
    file: UploadFile,
    topic_id: uuid.UUID | None,
    title: str | None,
    declared_content_length: int | None,
    settings: Settings,
) -> MaterialOut:
    """Validate, stream, probe, and store an uploaded PDF material (MAT-1)."""
    get_owned_course(db, user, course_id)
    topic = _resolve_target_topic(db, course_id, topic_id)

    clean_name = sanitize_filename(file.filename)
    max_bytes = settings.max_upload_mb * 1024 * 1024

    if declared_content_length is not None and declared_content_length > max_bytes:
        raise PayloadTooLargeError(
            f"File exceeds maximum upload size of {settings.max_upload_mb} MB.",
            code="file_too_large",
        )

    settings.ensure_data_dirs()
    tmp_dir = settings.resolved_data_dir / "tmp"
    tmp_path = tmp_dir / f"{uuid.uuid4()}.tmp"

    total_bytes = 0
    sha256_hash = hashlib.sha256()
    header_bytes = b""

    try:
        with tmp_path.open("wb") as out_fh:
            while True:
                chunk = file.file.read(_CHUNK_BYTES)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise PayloadTooLargeError(
                        f"File exceeds maximum upload size of {settings.max_upload_mb} MB.",
                        code="file_too_large",
                    )
                if len(header_bytes) < len(_PDF_MAGIC):
                    need = len(_PDF_MAGIC) - len(header_bytes)
                    header_bytes += chunk[:need]
                sha256_hash.update(chunk)
                out_fh.write(chunk)

        if (
            not clean_name.lower().endswith(".pdf")
            or (file.content_type or "").lower() != "application/pdf"
            or total_bytes == 0
            or header_bytes != _PDF_MAGIC
        ):
            raise UnsupportedMediaTypeError(
                "Only valid PDF files are accepted.",
                code="invalid_file_type",
            )

        digest = sha256_hash.hexdigest()
        existing = db.execute(
            select(Material).where(
                Material.course_id == course_id,
                Material.sha256 == digest,
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError(
                "This file has already been uploaded to the course.",
                code="duplicate_material",
                details={"material_id": str(existing.id)},
            )

        probe = probe_pdf_in_subprocess(
            tmp_path,
            max_pages=settings.max_pdf_pages,
            timeout_seconds=settings.pdf_extraction_timeout_seconds,
        )

        material_id = uuid.uuid4()
        rel_path = f"uploads/{user.id}/{course_id}/{material_id}.pdf"
        dest_path = _safe_storage_path(settings, rel_path)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path.replace(dest_path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise

    resolved_title = (title or "").strip()[:255] or Path(clean_name).stem[:255] or "Untitled"
    material = Material(
        id=material_id,
        course_id=course_id,
        topic_id=topic.id,
        uploaded_by=user.id,
        title=resolved_title,
        original_filename=clean_name,
        storage_path=rel_path,
        mime_type="application/pdf",
        file_size_bytes=total_bytes,
        sha256=digest,
        page_count=probe.page_count,
        status=MaterialStatus.UPLOADED.value,
    )
    db.add(material)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        dest_path.unlink(missing_ok=True)
        raise ConflictError(
            "This file has already been uploaded to the course.",
            code="duplicate_material",
        ) from exc

    record_event(
        db,
        user_id=user.id,
        course_id=course_id,
        topic_id=topic.id,
        event_type=EventType.MATERIAL_UPLOADED,
        entity_type="material",
        entity_id=material.id,
        payload={"file_size_bytes": total_bytes, "page_count": probe.page_count},
    )
    db.commit()
    db.refresh(material)
    return MaterialOut.model_validate(material)


def list_materials(
    db: Session,
    user: User,
    course_id: uuid.UUID,
    *,
    topic_id: uuid.UUID | None = None,
    status_filter: MaterialStatus | None = None,
    limit: int = 20,
    offset: int = 0,
) -> PageOut[MaterialOut]:
    """List materials in an owned course (MAT-2)."""
    get_owned_course(db, user, course_id)
    where_clauses = [Material.course_id == course_id]
    if topic_id is not None:
        where_clauses.append(Material.topic_id == topic_id)
    if status_filter is not None:
        where_clauses.append(Material.status == status_filter.value)

    total = int(
        db.execute(select(func.count()).select_from(Material).where(*where_clauses)).scalar_one()
        or 0
    )
    rows = (
        db.execute(
            select(Material)
            .where(*where_clauses)
            .order_by(Material.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return PageOut[MaterialOut](
        items=[MaterialOut.model_validate(m) for m in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_material(
    db: Session,
    user: User,
    material_id: uuid.UUID,
    *,
    track: bool = False,
) -> MaterialOut:
    """Get a single owned material; record material_viewed only if track=True (MAT-3)."""
    material = get_owned_material(db, user, material_id)
    if track:
        record_event(
            db,
            user_id=user.id,
            course_id=material.course_id,
            topic_id=material.topic_id,
            event_type=EventType.MATERIAL_VIEWED,
            entity_type="material",
            entity_id=material.id,
        )
        db.commit()
    return MaterialOut.model_validate(material)


def update_material(
    db: Session,
    user: User,
    material_id: uuid.UUID,
    payload: MaterialUpdate,
) -> MaterialOut:
    """Update material title or topic_id within the same course (MAT-4)."""
    material = get_owned_material(db, user, material_id)
    if material.status == MaterialStatus.PROCESSING.value:
        raise ConflictError(
            "Material cannot be modified while processing.",
            code="material_busy",
        )

    if "topic_id" in payload.model_fields_set and payload.topic_id is not None:
        target_topic = db.get(Topic, payload.topic_id)
        if target_topic is None:
            raise NotFoundError("Topic not found.")
        get_owned_course(db, user, target_topic.course_id)
        if target_topic.course_id != material.course_id:
            raise ValidationFailedError(
                "Target topic must belong to the same course.",
                code="invalid_topic",
            )
        prev_topic = db.get(Topic, material.topic_id)
        material.topic_id = target_topic.id
        if target_topic.classification_status == "needs_review":
            target_topic.classification_status = "user_confirmed"
        # Reassign chunks that had no topic or were tied to the old/default placeholder topic
        chunks = list(
            db.execute(select(DocumentChunk).where(DocumentChunk.material_id == material.id))
            .scalars()
            .all()
        )
        for ch in chunks:
            if ch.topic_id is None or (prev_topic is not None and prev_topic.is_default):
                ch.topic_id = target_topic.id
        summary = dict(material.classification_summary or {})
        summary["status"] = "user_confirmed"
        summary["primary_topic_id"] = str(target_topic.id)
        summary["primary_topic_title"] = target_topic.title
        summary["requires_manual_assignment"] = False
        if not summary.get("topic_titles"):
            summary["topic_titles"] = [target_topic.title]
            summary["topic_ids"] = [str(target_topic.id)]
        material.classification_summary = summary

    if "title" in payload.model_fields_set and payload.title is not None:
        material.title = payload.title

    db.commit()
    db.refresh(material)
    return MaterialOut.model_validate(material)


def delete_material(
    db: Session,
    user: User,
    material_id: uuid.UUID,
    settings: Settings,
) -> None:
    """Delete an owned material, its vectors, DB chunks, and stored file (MAT-5)."""
    material = get_owned_material(db, user, material_id)
    course = db.get(Course, material.course_id)
    file_path = _safe_storage_path(settings, material.storage_path)

    vector_ids = list(
        db.execute(select(DocumentChunk.vector_id).where(DocumentChunk.material_id == material_id))
        .scalars()
        .all()
    )
    if vector_ids and course is not None:
        get_vector_store(settings).remove((course.owner_id, course.id), vector_ids)

    db.delete(material)
    db.commit()
    file_path.unlink(missing_ok=True)


def reprocess_material(
    db: Session,
    user: User,
    material_id: uuid.UUID,
) -> MaterialOut:
    """Reset a failed or ready material to uploaded for re-ingestion (MAT-6)."""
    material = get_owned_material(db, user, material_id)
    if material.status == MaterialStatus.PROCESSING.value:
        raise ConflictError(
            "Material is currently processing.",
            code="material_busy",
        )
    material.status = MaterialStatus.UPLOADED.value
    material.processing_stage = None
    material.error_code = None
    material.error_message = None
    db.commit()
    db.refresh(material)
    return MaterialOut.model_validate(material)


def list_material_chunks(
    db: Session,
    user: User,
    material_id: uuid.UUID,
    *,
    limit: int = 20,
    offset: int = 0,
) -> PageOut[DocumentChunkOut]:
    """List extracted chunks for an owned material in chunk_index order (MAT-8)."""
    get_owned_material(db, user, material_id)
    total = int(
        db.execute(
            select(func.count())
            .select_from(DocumentChunk)
            .where(DocumentChunk.material_id == material_id)
        ).scalar_one()
        or 0
    )
    rows = (
        db.execute(
            select(DocumentChunk)
            .where(DocumentChunk.material_id == material_id)
            .order_by(DocumentChunk.chunk_index.asc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return PageOut[DocumentChunkOut](
        items=[DocumentChunkOut.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def run_material_ingestion(material_id: uuid.UUID, settings: Settings) -> str | None:
    """Background task entrypoint to run IngestionWorkflow for one material."""
    workflow = IngestionWorkflow(
        session_factory=get_session_factory(),
        embedder=get_embedder(settings),
        vector_store=get_vector_store(settings),
        settings=settings,
    )
    return workflow.run(material_id)


def get_material_file_info(
    db: Session,
    user: User,
    material_id: uuid.UUID,
    settings: Settings,
) -> tuple[Path, str]:
    """Resolve safe file path and display filename for download (MAT-7)."""
    material = get_owned_material(db, user, material_id)
    file_path = _safe_storage_path(settings, material.storage_path)
    if not file_path.is_file():
        raise NotFoundError("Material file not found.")
    return file_path, material.original_filename
