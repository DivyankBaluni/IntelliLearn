"""Integration tests for T-203: reindex and scripts/check_index.py consistency."""

import sys
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.enums import MaterialStatus
from app.modules.courses.models import Course
from app.modules.materials.models import DocumentChunk, Material
from app.modules.topics.models import Topic
from app.modules.users.models import User
from app.rag.embedder import FakeEmbedder
from app.rag.reindex import reindex_course
from app.rag.vector_store import FaissVectorStore

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.check_index import check_index_consistency  # noqa: E402


def test_check_index_detects_mismatch_and_reindex_restores_consistency(
    db_tx: Session,
    tmp_path: Path,
) -> None:
    user = User(email=f"idx-{uuid.uuid4()}@test.local", display_name="Test")
    db_tx.add(user)
    db_tx.flush()

    course = Course(owner_id=user.id, title=f"Idx Course {uuid.uuid4()}")
    db_tx.add(course)
    db_tx.flush()

    topic = Topic(course_id=course.id, title="General", position=0, is_default=True)
    db_tx.add(topic)
    db_tx.flush()

    mat = Material(
        course_id=course.id,
        topic_id=topic.id,
        uploaded_by=user.id,
        title="Notes",
        original_filename="notes.pdf",
        storage_path=f"uploads/{user.id}/{course.id}/m.pdf",
        file_size_bytes=123,
        sha256="a" * 64,
        status=MaterialStatus.READY.value,
        chunk_count=2,
    )
    db_tx.add(mat)
    db_tx.flush()

    c1 = DocumentChunk(
        material_id=mat.id,
        course_id=course.id,
        chunk_index=0,
        content="Deadlock requires mutual exclusion.",
        word_count=4,
        page_start=1,
        page_end=1,
        embedding_model="old-model",
    )
    c2 = DocumentChunk(
        material_id=mat.id,
        course_id=course.id,
        chunk_index=1,
        content="Virtual memory uses page tables.",
        word_count=5,
        page_start=2,
        page_end=2,
        embedding_model="old-model",
    )
    db_tx.add_all([c1, c2])
    db_tx.flush()

    store = FaissVectorStore(tmp_path / "indexes", dim=384)
    embedder = FakeEmbedder(dim=384)

    # 1. Missing FAISS file -> check_index_consistency detects mismatch
    issues_missing = check_index_consistency(db_tx, store)
    assert any(i.course_id == str(course.id) for i in issues_missing)

    # 2. Reindex rebuilds FAISS from DB chunks
    report = reindex_course(db_tx, course.id, embedder=embedder, vector_store=store)
    assert report.chunk_count == 2
    assert report.embedding_model == embedder.model_name

    # Filter issues only to our test course (db_tx may see other courses with no index in tmp_path)
    issues_after = [
        i for i in check_index_consistency(db_tx, store) if i.course_id == str(course.id)
    ]
    assert issues_after == []

    # 3. Orphan vector in FAISS -> check_index_consistency detects orphan
    store.add((user.id, course.id), [99999999], embedder.embed(["orphan"]))
    issues_orphan = [
        i for i in check_index_consistency(db_tx, store) if i.course_id == str(course.id)
    ]
    assert len(issues_orphan) == 1
    assert "orphan_in_faiss=1" in issues_orphan[0].reason
