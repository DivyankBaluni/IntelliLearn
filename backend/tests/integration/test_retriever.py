"""Integration tests for T-205: CourseRetriever isolation, filters, threshold, and diversity."""

import sys
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import MaterialStatus
from app.modules.courses.models import Course
from app.modules.materials.models import DocumentChunk, Material
from app.modules.topics.models import Topic
from app.modules.users.models import User
from app.rag.embedder import FakeEmbedder
from app.rag.retriever import CourseRetriever
from app.rag.vector_store import FaissVectorStore

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.calibrate_retrieval import evaluate_gold_set  # noqa: E402


def _seed_material_chunks(
    db: Session,
    *,
    user: User,
    course: Course,
    topic: Topic,
    title: str,
    texts: list[str],
    status: str = MaterialStatus.READY.value,
) -> Material:
    mat = Material(
        course_id=course.id,
        topic_id=topic.id,
        uploaded_by=user.id,
        title=title,
        original_filename=f"{title}.pdf",
        storage_path=f"uploads/{user.id}/{course.id}/{uuid.uuid4()}.pdf",
        file_size_bytes=1024,
        sha256=uuid.uuid4().hex + uuid.uuid4().hex,
        status=status,
        chunk_count=len(texts),
    )
    db.add(mat)
    db.flush()

    chunks = [
        DocumentChunk(
            material_id=mat.id,
            course_id=course.id,
            chunk_index=i,
            content=txt,
            word_count=len(txt.split()),
            page_start=i + 1,
            page_end=i + 1,
            embedding_model="fake-minilm-384",
        )
        for i, txt in enumerate(texts)
    ]
    db.add_all(chunks)
    db.flush()
    return mat


def test_retriever_cross_course_isolation_diversity_threshold_and_calibration(
    db_tx: Session, test_settings: Settings, tmp_path: Path
) -> None:
    cfg = test_settings.model_copy(
        update={"data_dir": tmp_path, "retrieval_candidates": 2, "retrieval_top_k": 4}
    )
    embedder = FakeEmbedder(dim=cfg.embedding_dim)
    store = FaissVectorStore(tmp_path / "indexes", dim=cfg.embedding_dim)
    retriever = CourseRetriever(embedder=embedder, vector_store=store, settings=cfg)

    user = User(email=f"ret-{uuid.uuid4()}@test.local", display_name="Student")
    db_tx.add(user)
    db_tx.flush()

    course_a = Course(owner_id=user.id, title=f"Course A {uuid.uuid4()}")
    course_b = Course(owner_id=user.id, title=f"Course B {uuid.uuid4()}")
    db_tx.add_all([course_a, course_b])
    db_tx.flush()

    topic_a1 = Topic(course_id=course_a.id, title="Deadlocks", position=0, is_default=True)
    topic_a2 = Topic(course_id=course_a.id, title="Memory", position=1, is_default=False)
    topic_b1 = Topic(course_id=course_b.id, title="General", position=0, is_default=True)
    db_tx.add_all([topic_a1, topic_a2, topic_b1])
    db_tx.flush()

    # Course A, Topic 1: 5 chunks about deadlock (tests diversity cap max 3 per material)
    mat_a1 = _seed_material_chunks(
        db_tx,
        user=user,
        course=course_a,
        topic=topic_a1,
        title="os_notes",
        texts=[
            "Deadlock requires mutual exclusion hold and wait no preemption circular wait.",
            "Deadlock prevention breaks one of the four necessary deadlock conditions.",
            "Deadlock avoidance uses banker algorithm for safe resource allocation.",
            "Deadlock detection builds wait-for graph to find cycles in processes.",
            "Deadlock recovery terminates processes or preempts resources.",
        ],
    )
    # Course A, Topic 2: 2 chunks about memory
    mat_a2 = _seed_material_chunks(
        db_tx,
        user=user,
        course=course_a,
        topic=topic_a2,
        title="mem_notes",
        texts=[
            "Virtual memory maps virtual addresses to physical page frames.",
            "Page replacement uses LRU or clock algorithms to evict pages.",
        ],
    )
    # Course B: identical deadlock text — MUST NEVER be returned for Course A!
    mat_b = _seed_material_chunks(
        db_tx,
        user=user,
        course=course_b,
        topic=topic_b1,
        title="other_course_secret",
        texts=[
            "Deadlock requires mutual exclusion hold and wait no preemption secret_b.",
        ],
    )

    for mat, c in [(mat_a1, course_a), (mat_a2, course_a), (mat_b, course_b)]:
        rows = db_tx.query(DocumentChunk).filter(DocumentChunk.material_id == mat.id).all()
        store.add(
            (user.id, c.id),
            [int(r.vector_id) for r in rows],
            embedder.embed([r.content for r in rows]),
        )

    # 1. Cross-course isolation + diversity cap (max 3 from mat_a1)
    res_a = retriever.retrieve(
        db_tx,
        course_id=course_a.id,
        query="What are the four conditions for deadlock?",
    )
    assert len(res_a.chunks) <= 3
    assert all(ch.material_id == mat_a1.id for ch in res_a.chunks)
    assert all("secret_b" not in ch.content for ch in res_a.chunks)

    # 2. Topic filter + over-fetch retry (retrieval_candidates=2 < retrieval_top_k=4)
    res_mem = retriever.retrieve(
        db_tx,
        course_id=course_a.id,
        topic_id=topic_a2.id,
        query="virtual memory page frames",
    )
    assert len(res_mem.chunks) >= 1
    assert all(ch.topic_id == topic_a2.id for ch in res_mem.chunks)

    # 3. Single-material scope bypasses diversity cap of 3
    res_single_mat = retriever.retrieve(
        db_tx,
        course_id=course_a.id,
        material_ids=[mat_a1.id],
        query="deadlock",
        min_score=0.0,
        top_k=5,
    )
    assert len(res_single_mat.chunks) == 5  # top_k=5 when single-material scoped

    # 4. Unrelated query below threshold -> empty ("not covered")
    res_empty = retriever.retrieve(
        db_tx,
        course_id=course_a.id,
        query="chocolate chip cookie baking recipe",
    )
    assert res_empty.chunks == []

    # 5. Calibration script evaluation against gold_qa_example.jsonl
    gold_path = _REPO_ROOT / "backend" / "tests" / "fixtures" / "gold_qa_example.jsonl"
    report = evaluate_gold_set(retriever, db_tx, course_id=course_a.id, gold_path=gold_path)
    assert report["total_questions"] == 3
    assert report["answerable_questions"] == 2
    assert report["unanswerable_questions"] == 1
    assert report["recall_at_6"] is not None


def test_retriever_hybrid_lexical_finds_acronyms_and_comparison_terms(
    db_tx: Session, test_settings: Settings, tmp_path: Path
) -> None:
    """Hybrid dense + lexical scoring surfaces acronym/comparison chunks missed by dense-only."""
    cfg = test_settings.model_copy(
        update={
            "data_dir": tmp_path,
            "retrieval_candidates": 2,
            "retrieval_top_k": 4,
            "retrieval_min_score": 0.30,
        }
    )
    embedder = FakeEmbedder(dim=cfg.embedding_dim)
    store = FaissVectorStore(tmp_path / "indexes", dim=cfg.embedding_dim)
    retriever = CourseRetriever(embedder=embedder, vector_store=store, settings=cfg)

    user = User(email=f"hyb-{uuid.uuid4()}@test.local", display_name="Student")
    db_tx.add(user)
    db_tx.flush()

    course = Course(owner_id=user.id, title=f"OS Hybrid {uuid.uuid4()}")
    db_tx.add(course)
    db_tx.flush()

    topic = Topic(course_id=course.id, title="CPU Scheduling", position=0, is_default=True)
    db_tx.add(topic)
    db_tx.flush()

    mat = _seed_material_chunks(
        db_tx,
        user=user,
        course=course,
        topic=topic,
        title="os_notes",
        texts=[
            "File management uses VFS, ext4, and contiguous allocation methods.",
            "Disk scheduling algorithms include SSTF, SCAN, and C-SCAN.",
            (
                "FCFS scheduling is non-preemptive and suffers from the convoy effect, "
                "whereas SJF minimizes average waiting time."
            ),
            "Round Robin uses a time quantum for preemptive time-sharing.",
        ],
    )
    rows = db_tx.query(DocumentChunk).filter(DocumentChunk.material_id == mat.id).all()
    store.add(
        (user.id, course.id),
        [int(r.vector_id) for r in rows],
        embedder.embed([r.content for r in rows]),
    )

    res_cmp = retriever.retrieve(db_tx, course_id=course.id, query="Compare FCFS and SJF.")
    assert len(res_cmp.chunks) >= 1
    assert "FCFS" in res_cmp.chunks[0].content
    assert "SJF" in res_cmp.chunks[0].content

    res_sjf = retriever.retrieve(db_tx, course_id=course.id, query="SJF")
    assert len(res_sjf.chunks) >= 1
    assert "SJF" in res_sjf.chunks[0].content
