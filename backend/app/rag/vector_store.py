"""Per-course FAISS vector store with atomic persistence and locking (docs/05 §5.2)."""

from __future__ import annotations

import os
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol, runtime_checkable
from uuid import UUID

import faiss
import numpy as np

CourseKey = tuple[UUID, UUID]


class VectorStoreError(Exception):
    """Raised on vector index read/write/consistency failures."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@runtime_checkable
class VectorStore(Protocol):
    """Abstract vector storage interface (FAISS in MVP, swappable to pgvector later)."""

    def add(self, course_key: CourseKey, ids: Sequence[int], vectors: np.ndarray) -> None: ...
    def remove(self, course_key: CourseKey, ids: Sequence[int]) -> int: ...
    def search(
        self, course_key: CourseKey, query_vec: np.ndarray, k: int
    ) -> list[tuple[int, float]]: ...
    def count(self, course_key: CourseKey) -> int: ...
    def delete_course(self, course_key: CourseKey) -> None: ...


class FaissVectorStore:
    """Per-course FAISS IndexIDMap2(IndexFlatIP) store (`indexes/<user_id>/<course_id>.faiss`)."""

    def __init__(self, indexes_dir: Path, *, dim: int = 384) -> None:
        self.indexes_dir = indexes_dir
        self.dim = dim
        self._indexes: dict[CourseKey, Any] = {}
        self._locks: dict[CourseKey, threading.RLock] = {}
        self._global_lock = threading.Lock()

    def _get_lock(self, course_key: CourseKey) -> threading.RLock:
        with self._global_lock:
            lock = self._locks.get(course_key)
            if lock is None:
                lock = threading.RLock()
                self._locks[course_key] = lock
            return lock

    def index_path(self, course_key: CourseKey) -> Path:
        user_id, course_id = course_key
        return self.indexes_dir / str(user_id) / f"{course_id}.faiss"

    def _new_empty_index(self) -> Any:
        return faiss.IndexIDMap2(faiss.IndexFlatIP(self.dim))

    def _load_or_create(self, course_key: CourseKey, *, create_if_missing: bool) -> Any | None:
        cached = self._indexes.get(course_key)
        if cached is not None:
            return cached

        path = self.index_path(course_key)
        if not path.exists():
            if not create_if_missing:
                return None
            idx = self._new_empty_index()
            self._indexes[course_key] = idx
            return idx

        try:
            idx = faiss.read_index(str(path))
        except Exception as exc:
            raise VectorStoreError(
                "index_unavailable",
                f"Corrupt or unreadable FAISS index at {path.name}.",
            ) from exc

        if int(idx.d) != self.dim:
            raise VectorStoreError(
                "index_unavailable",
                f"Stale FAISS index dimension ({idx.d} != {self.dim}); reindex required.",
            )

        self._indexes[course_key] = idx
        return idx

    def _persist_atomic(self, course_key: CourseKey, index: Any) -> None:
        path = self.index_path(course_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(f".faiss.tmp.{os.getpid()}")
        try:
            faiss.write_index(index, str(tmp_path))
            os.replace(tmp_path, path)
        except Exception as exc:
            tmp_path.unlink(missing_ok=True)
            raise VectorStoreError(
                "index_write_failed",
                "Failed to persist FAISS index atomically.",
            ) from exc

    @staticmethod
    def _prepare_vectors(vectors: np.ndarray, dim: int) -> np.ndarray:
        arr = np.ascontiguousarray(vectors, dtype=np.float32)
        if arr.ndim == 1:
            arr = arr.reshape(1, -1)
        if arr.shape[1] != dim:
            raise VectorStoreError(
                "index_write_failed",
                f"Vector dimension mismatch: {arr.shape[1]} != {dim}.",
            )
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        safe_norms = np.where(norms > 0.0, norms, 1.0)
        return np.ascontiguousarray(arr / safe_norms, dtype=np.float32)

    def add(self, course_key: CourseKey, ids: Sequence[int], vectors: np.ndarray) -> None:
        if len(ids) == 0:
            return
        lock = self._get_lock(course_key)
        with lock:
            vecs = self._prepare_vectors(vectors, self.dim)
            if len(ids) != vecs.shape[0]:
                raise VectorStoreError(
                    "index_write_failed",
                    "Vector ID count does not match vector rows.",
                )
            id_arr = np.ascontiguousarray(ids, dtype=np.int64)
            idx = self._load_or_create(course_key, create_if_missing=True)
            if idx is None:
                raise VectorStoreError("index_unavailable", "Failed to initialize FAISS index.")
            # Remove any existing matching IDs first so retries are idempotent
            idx.remove_ids(id_arr)
            idx.add_with_ids(vecs, id_arr)
            self._persist_atomic(course_key, idx)

    def remove(self, course_key: CourseKey, ids: Sequence[int]) -> int:
        if len(ids) == 0:
            return 0
        lock = self._get_lock(course_key)
        with lock:
            idx = self._load_or_create(course_key, create_if_missing=False)
            if idx is None:
                return 0
            id_arr = np.ascontiguousarray(ids, dtype=np.int64)
            removed = int(idx.remove_ids(id_arr))
            if removed > 0:
                self._persist_atomic(course_key, idx)
            return removed

    def replace_course_index(
        self, course_key: CourseKey, ids: Sequence[int], vectors: np.ndarray
    ) -> None:
        """Atomically rebuild and replace a course's entire FAISS index."""
        lock = self._get_lock(course_key)
        with lock:
            idx = self._new_empty_index()
            if len(ids) > 0:
                vecs = self._prepare_vectors(vectors, self.dim)
                if len(ids) != vecs.shape[0]:
                    raise VectorStoreError(
                        "index_write_failed",
                        "Vector ID count does not match vector rows.",
                    )
                id_arr = np.ascontiguousarray(ids, dtype=np.int64)
                idx.add_with_ids(vecs, id_arr)
            self._persist_atomic(course_key, idx)
            self._indexes[course_key] = idx

    def search(
        self, course_key: CourseKey, query_vec: np.ndarray, k: int
    ) -> list[tuple[int, float]]:
        if k <= 0:
            return []
        lock = self._get_lock(course_key)
        with lock:
            idx = self._load_or_create(course_key, create_if_missing=False)
            if idx is None or int(idx.ntotal) == 0:
                return []
            q = self._prepare_vectors(query_vec, self.dim)
            actual_k = min(k, int(idx.ntotal))
            scores, ids = idx.search(q, actual_k)
            results: list[tuple[int, float]] = []
            for vid, score in zip(ids[0].tolist(), scores[0].tolist(), strict=True):
                if int(vid) != -1:
                    results.append((int(vid), float(score)))
            return results

    def count(self, course_key: CourseKey) -> int:
        lock = self._get_lock(course_key)
        with lock:
            idx = self._load_or_create(course_key, create_if_missing=False)
            return int(idx.ntotal) if idx is not None else 0

    def get_ids(self, course_key: CourseKey) -> set[int]:
        """Return all vector IDs currently stored in the course index."""
        lock = self._get_lock(course_key)
        with lock:
            idx = self._load_or_create(course_key, create_if_missing=False)
            if idx is None or int(idx.ntotal) == 0:
                return set()
            raw_ids = faiss.vector_to_array(idx.id_map).tolist()
            return {int(v) for v in raw_ids}

    def delete_course(self, course_key: CourseKey) -> None:
        lock = self._get_lock(course_key)
        with lock:
            self._indexes.pop(course_key, None)
            path = self.index_path(course_key)
            path.unlink(missing_ok=True)
            path.with_suffix(".faiss.tmp").unlink(missing_ok=True)

    def invalidate_cache(self, course_key: CourseKey | None = None) -> None:
        """Drop in-memory cached index(es) so subsequent calls reload from disk."""
        with self._global_lock:
            if course_key is None:
                self._indexes.clear()
            else:
                self._indexes.pop(course_key, None)
