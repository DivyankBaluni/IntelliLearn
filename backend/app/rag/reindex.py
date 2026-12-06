"""Rebuild per-course FAISS indexes from PostgreSQL document_chunks (docs/05 §5.2)."""

from __future__ import annotations

import argparse
import sys
import uuid
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_session_factory
from app.core.enums import MaterialStatus
from app.modules.courses.models import Course
from app.modules.materials.models import DocumentChunk, Material
from app.rag.embedder import Embedder, SentenceTransformerEmbedder
from app.rag.vector_store import FaissVectorStore


@dataclass(frozen=True)
class ReindexReport:
    """Summary of a single course reindex operation."""

    course_id: uuid.UUID
    owner_id: uuid.UUID
    chunk_count: int
    embedding_model: str
    dry_run: bool


def reindex_course(
    db: Session,
    course_id: uuid.UUID,
    *,
    embedder: Embedder,
    vector_store: FaissVectorStore,
    dry_run: bool = False,
) -> ReindexReport:
    """Rebuild the FAISS index for one course from `document_chunks.content`."""
    course = db.get(Course, course_id)
    if course is None:
        raise ValueError(f"Course {course_id} not found.")

    rows = db.execute(
        select(DocumentChunk.vector_id, DocumentChunk.content)
        .join(Material, Material.id == DocumentChunk.material_id)
        .where(
            DocumentChunk.course_id == course_id,
            Material.status == MaterialStatus.READY.value,
        )
        .order_by(DocumentChunk.vector_id.asc())
    ).all()

    if dry_run:
        return ReindexReport(
            course_id=course.id,
            owner_id=course.owner_id,
            chunk_count=len(rows),
            embedding_model=embedder.model_name,
            dry_run=True,
        )

    course_key = (course.owner_id, course.id)
    if not rows:
        vector_store.replace_course_index(course_key, [], embedder.embed([]))
        return ReindexReport(
            course_id=course.id,
            owner_id=course.owner_id,
            chunk_count=0,
            embedding_model=embedder.model_name,
            dry_run=False,
        )

    vector_ids = [int(r[0]) for r in rows]
    texts = [str(r[1]) for r in rows]
    vectors = embedder.embed(texts)
    vector_store.replace_course_index(course_key, vector_ids, vectors)

    db.execute(
        update(DocumentChunk)
        .where(DocumentChunk.course_id == course_id)
        .values(embedding_model=embedder.model_name)
    )
    db.execute(
        update(Material)
        .where(Material.course_id == course_id, Material.status == MaterialStatus.READY.value)
        .values(embedding_model=embedder.model_name)
    )
    db.commit()

    return ReindexReport(
        course_id=course.id,
        owner_id=course.owner_id,
        chunk_count=len(vector_ids),
        embedding_model=embedder.model_name,
        dry_run=False,
    )


def reindex_all(
    db: Session,
    *,
    embedder: Embedder,
    vector_store: FaissVectorStore,
    dry_run: bool = False,
) -> list[ReindexReport]:
    """Rebuild FAISS indexes for all courses in the database."""
    course_ids = list(
        db.execute(select(Course.id).order_by(Course.created_at.asc())).scalars().all()
    )
    return [
        reindex_course(db, cid, embedder=embedder, vector_store=vector_store, dry_run=dry_run)
        for cid in course_ids
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rebuild FAISS indexes from PostgreSQL chunks.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--course", type=uuid.UUID, help="Course UUID to reindex.")
    group.add_argument("--all", action="store_true", help="Reindex all courses.")
    parser.add_argument("--dry-run", action="store_true", help="Report counts without writing.")
    args = parser.parse_args(argv)

    settings = get_settings()
    settings.ensure_data_dirs()
    embedder = SentenceTransformerEmbedder(
        settings.embedding_model,
        dim=settings.embedding_dim,
        device=settings.embedding_device,
        batch_size=settings.embedding_batch_size,
    )
    vector_store = FaissVectorStore(
        settings.resolved_data_dir / "indexes",
        dim=settings.embedding_dim,
    )

    with get_session_factory()() as db:
        if args.all:
            reports = reindex_all(
                db, embedder=embedder, vector_store=vector_store, dry_run=args.dry_run
            )
        else:
            reports = [
                reindex_course(
                    db,
                    args.course,
                    embedder=embedder,
                    vector_store=vector_store,
                    dry_run=args.dry_run,
                )
            ]

    for rep in reports:
        prefix = "[DRY-RUN] " if rep.dry_run else ""
        print(
            f"{prefix}course={rep.course_id} chunks={rep.chunk_count} model={rep.embedding_model}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
