"""Unit tests for T-203: FakeEmbedder and FaissVectorStore (docs/05 §5.2)."""

import uuid
from pathlib import Path

import faiss
import numpy as np
import pytest

from app.rag.embedder import FakeEmbedder
from app.rag.vector_store import FaissVectorStore, VectorStoreError


def test_fake_embedder_returns_unit_vectors_and_token_overlap_similarity() -> None:
    embedder = FakeEmbedder(dim=384)
    vecs = embedder.embed(
        [
            "deadlock mutual exclusion hold and wait circular wait",
            "four conditions for deadlock mutual exclusion circular wait",
            "photosynthesis chlorophyll sunlight glucose",
        ]
    )
    assert vecs.dtype == np.float32
    assert vecs.shape == (3, 384)
    norms = np.linalg.norm(vecs, axis=1)
    np.testing.assert_allclose(norms, np.ones(3), atol=1e-5)

    sim_related = float(np.dot(vecs[0], vecs[1]))
    sim_unrelated = float(np.dot(vecs[0], vecs[2]))
    assert sim_related > 0.30
    assert sim_related > sim_unrelated


def test_faiss_vector_store_add_search_remove_persist_and_delete(tmp_path: Path) -> None:
    embedder = FakeEmbedder(dim=384)
    store = FaissVectorStore(tmp_path / "indexes", dim=384)
    course_key = (uuid.uuid4(), uuid.uuid4())

    vecs = embedder.embed(["deadlock conditions", "virtual memory paging"])
    store.add(course_key, [101, 102], vecs)
    assert store.count(course_key) == 2
    assert store.get_ids(course_key) == {101, 102}

    # Reload from disk in a fresh store instance
    store_reloaded = FaissVectorStore(tmp_path / "indexes", dim=384)
    assert store_reloaded.count(course_key) == 2

    q = embedder.embed(["deadlock conditions"])
    hits = store_reloaded.search(course_key, q, k=2)
    assert hits[0][0] == 101
    assert hits[0][1] > 0.9

    removed = store_reloaded.remove(course_key, [101])
    assert removed == 1
    assert store_reloaded.count(course_key) == 1
    assert store_reloaded.get_ids(course_key) == {102}

    store_reloaded.delete_course(course_key)
    assert store_reloaded.count(course_key) == 0
    assert not store_reloaded.index_path(course_key).exists()


def test_faiss_vector_store_detects_corrupt_and_dimension_mismatch(tmp_path: Path) -> None:
    store = FaissVectorStore(tmp_path / "indexes", dim=384)
    course_key = (uuid.uuid4(), uuid.uuid4())
    idx_path = store.index_path(course_key)
    idx_path.parent.mkdir(parents=True, exist_ok=True)

    # Corrupt file
    idx_path.write_bytes(b"not-a-valid-faiss-index")
    with pytest.raises(VectorStoreError) as exc_corrupt:
        store.count(course_key)
    assert exc_corrupt.value.code == "index_unavailable"

    # Dimension mismatch file (dim=16 instead of 384)
    wrong_idx = faiss.IndexIDMap2(faiss.IndexFlatIP(16))
    faiss.write_index(wrong_idx, str(idx_path))
    store.invalidate_cache(course_key)
    with pytest.raises(VectorStoreError) as exc_dim:
        store.count(course_key)
    assert exc_dim.value.code == "index_unavailable"


def test_faiss_vector_store_replace_course_index_is_atomic(tmp_path: Path) -> None:
    embedder = FakeEmbedder(dim=384)
    store = FaissVectorStore(tmp_path / "indexes", dim=384)
    course_key = (uuid.uuid4(), uuid.uuid4())

    store.add(course_key, [1, 2], embedder.embed(["first", "second"]))
    assert store.get_ids(course_key) == {1, 2}

    store.replace_course_index(course_key, [10], embedder.embed(["replacement"]))
    assert store.get_ids(course_key) == {10}
    assert store.count(course_key) == 1
