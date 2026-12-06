"""Embedding protocol, SentenceTransformer implementation, and FakeEmbedder (docs/02, 05, 08)."""

from __future__ import annotations

import hashlib
import re
import threading
from collections.abc import Sequence
from typing import Any, Protocol, runtime_checkable

import numpy as np

_TOKEN_RE = re.compile(r"[a-z0-9]+")


class EmbedderError(Exception):
    """Raised when embedding model loading or inference fails."""

    def __init__(self, message: str, *, code: str = "embedding_unavailable") -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@runtime_checkable
class Embedder(Protocol):
    """Framework-agnostic text embedding interface."""

    model_name: str
    dim: int

    def embed(self, texts: Sequence[str]) -> np.ndarray: ...


def _l2_normalize(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    safe_norms = np.where(norms > 0.0, norms, 1.0)
    return np.asarray(matrix / safe_norms, dtype=np.float32)


class FakeEmbedder:
    """Deterministic bag-of-hashed-tokens unit-vector embedder for tests (docs/08 §3)."""

    def __init__(
        self,
        *,
        model_name: str = "fake-minilm-384",
        dim: int = 384,
    ) -> None:
        self.model_name = model_name
        self.dim = dim

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)

        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row_idx, text in enumerate(texts):
            tokens = _TOKEN_RE.findall(text.lower())
            if not tokens:
                tokens = [text or "empty"]
            for tok in tokens:
                digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
                val = int.from_bytes(digest, "little", signed=False)
                bucket = val % self.dim
                sign = 1.0 if ((val >> 63) & 1) == 0 else -1.0
                out[row_idx, bucket] += sign
        return _l2_normalize(out)


class SentenceTransformerEmbedder:
    """Lazy-loaded CPU/CUDA SentenceTransformer embedder with thread-safe singleton init."""

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        *,
        dim: int = 384,
        device: str = "cpu",
        batch_size: int = 32,
    ) -> None:
        self.model_name = model_name
        self.dim = dim
        self.device = device
        self.batch_size = batch_size
        self._model: Any = None
        self._lock = threading.Lock()

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def _get_model(self) -> Any:
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is None:
                try:
                    from sentence_transformers import SentenceTransformer

                    # Never pass trust_remote_code=True (docs/07 §11)
                    self._model = SentenceTransformer(self.model_name, device=self.device)
                except Exception as exc:
                    raise EmbedderError(
                        "Embedding model could not be loaded.",
                        code="embedding_unavailable",
                    ) from exc
        return self._model

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        model = self._get_model()
        try:
            vectors = model.encode(
                list(texts),
                batch_size=self.batch_size,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
            arr = np.asarray(vectors, dtype=np.float32)
            if arr.ndim == 1:
                arr = arr.reshape(1, -1)
            if arr.shape[1] != self.dim:
                raise EmbedderError(
                    f"Embedding dimension mismatch: got {arr.shape[1]}, expected {self.dim}."
                )
            return _l2_normalize(arr)
        except EmbedderError:
            raise
        except Exception as exc:
            raise EmbedderError(
                "Embedding computation failed.",
                code="embedding_unavailable",
            ) from exc
