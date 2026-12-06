"""Consistency check between PostgreSQL document_chunks and per-course FAISS indexes."""

from __future__ import annotations

import argparse
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_BACKEND_DIR = _REPO_ROOT / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.db import get_session_factory  # noqa: E402
from app.core.enums import MaterialStatus  # noqa: E402
from app.modules.courses.models import Course  # noqa: E402
from app.modules.materials.models import DocumentChunk, Material  # noqa: E402
from app.rag.vector_store import FaissVectorStore, VectorStoreError  # noqa: E402


@dataclass(frozen=True)
class CourseIndexIssue:
    """Single consistency discrepancy between DB and FAISS."""

    course_id: str
    owner_id: str
    db_count: int
    faiss_count: int | None
    reason: str


def check_index_consistency(
    db: Session,
    vector_store: FaissVectorStore,
    *,
    verbose: bool = False,
) -> list[CourseIndexIssue]:
    """Compare DB `document_chunks` against on-disk FAISS indexes; return list of issues."""
    issues: list[CourseIndexIssue] = []

    courses = db.execute(select(Course.id, Course.owner_id)).all()
    course_owners: dict[uuid.UUID, uuid.UUID] = {cid: uid for cid, uid in courses}

    chunk_rows = db.execute(
        select(DocumentChunk.course_id, DocumentChunk.vector_id)
        .join(Material, Material.id == DocumentChunk.material_id)
        .where(Material.status == MaterialStatus.READY.value)
    ).all()

    db_ids_by_course: dict[uuid.UUID, set[int]] = {}
    for cid, vid in chunk_rows:
        db_ids_by_course.setdefault(cid, set()).add(int(vid))

    checked_keys: set[tuple[uuid.UUID, uuid.UUID]] = set()

    for course_id, owner_id in course_owners.items():
        course_key = (owner_id, course_id)
        checked_keys.add(course_key)
        expected_ids = db_ids_by_course.get(course_id, set())
        index_path = vector_store.index_path(course_key)

        if not expected_ids and not index_path.exists():
            if verbose:
                print(f"OK course={course_id} db=0 faiss=absent")
            continue

        try:
            faiss_ids = vector_store.get_ids(course_key)
            faiss_cnt = len(faiss_ids)
        except VectorStoreError as exc:
            issues.append(
                CourseIndexIssue(
                    course_id=str(course_id),
                    owner_id=str(owner_id),
                    db_count=len(expected_ids),
                    faiss_count=None,
                    reason=exc.message,
                )
            )
            continue

        missing_in_faiss = expected_ids - faiss_ids
        orphan_in_faiss = faiss_ids - expected_ids
        if missing_in_faiss or orphan_in_faiss:
            issues.append(
                CourseIndexIssue(
                    course_id=str(course_id),
                    owner_id=str(owner_id),
                    db_count=len(expected_ids),
                    faiss_count=faiss_cnt,
                    reason=(
                        f"ID mismatch: missing_in_faiss={len(missing_in_faiss)}, "
                        f"orphan_in_faiss={len(orphan_in_faiss)}"
                    ),
                )
            )
        elif verbose:
            print(f"OK course={course_id} db={len(expected_ids)} faiss={faiss_cnt}")

    # Check for orphan .faiss files on disk not belonging to any known course
    indexes_dir = vector_store.indexes_dir
    if indexes_dir.exists():
        for faiss_file in indexes_dir.glob("*/*.faiss"):
            try:
                uid = uuid.UUID(faiss_file.parent.name)
                cid = uuid.UUID(faiss_file.stem)
            except ValueError:
                issues.append(
                    CourseIndexIssue(
                        course_id=faiss_file.stem,
                        owner_id=faiss_file.parent.name,
                        db_count=0,
                        faiss_count=None,
                        reason=f"Unexpected index filename: {faiss_file.name}",
                    )
                )
                continue
            if (uid, cid) not in checked_keys:
                issues.append(
                    CourseIndexIssue(
                        course_id=str(cid),
                        owner_id=str(uid),
                        db_count=0,
                        faiss_count=None,
                        reason="Orphan FAISS index file with no matching course in DB.",
                    )
                )

    return issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify PostgreSQL and FAISS index consistency.")
    parser.add_argument("--verbose", action="store_true", help="Print per-course status.")
    args = parser.parse_args(argv)

    settings = get_settings()
    vector_store = FaissVectorStore(
        settings.resolved_data_dir / "indexes",
        dim=settings.embedding_dim,
    )

    with get_session_factory()() as db:
        issues = check_index_consistency(db, vector_store, verbose=args.verbose)

    if issues:
        for issue in issues:
            print(
                f"MISMATCH course={issue.course_id} db={issue.db_count} "
                f"faiss={issue.faiss_count} reason={issue.reason}",
                file=sys.stderr,
            )
        return 1

    print("Index consistency check passed: 0 mismatches.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
