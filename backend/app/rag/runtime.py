"""Process-level singleton accessors for in-memory FAISS stores and embedder (docs/02 §3.1)."""

from __future__ import annotations

import threading

from app.core.config import Settings
from app.rag.embedder import Embedder, FakeEmbedder, SentenceTransformerEmbedder
from app.rag.vector_store import FaissVectorStore

_LOCK = threading.Lock()
_VECTOR_STORES: dict[tuple[str, int], FaissVectorStore] = {}
_EMBEDDERS: dict[tuple[str, str, int, str, int], Embedder] = {}


def get_vector_store(settings: Settings) -> FaissVectorStore:
    """Return the shared FaissVectorStore instance for the configured indexes directory."""
    indexes_dir = (settings.resolved_data_dir / "indexes").resolve()
    key = (str(indexes_dir), settings.embedding_dim)
    with _LOCK:
        store = _VECTOR_STORES.get(key)
        if store is None:
            store = FaissVectorStore(indexes_dir, dim=settings.embedding_dim)
            _VECTOR_STORES[key] = store
        return store


def get_embedder(settings: Settings) -> Embedder:
    """Return the shared Embedder instance (FakeEmbedder in test env, MiniLM otherwise)."""
    key = (
        settings.environment,
        settings.embedding_model,
        settings.embedding_dim,
        settings.embedding_device,
        settings.embedding_batch_size,
    )
    with _LOCK:
        emb = _EMBEDDERS.get(key)
        if emb is None:
            if settings.environment == "test":
                emb = FakeEmbedder(dim=settings.embedding_dim)
            else:
                emb = SentenceTransformerEmbedder(
                    settings.embedding_model,
                    dim=settings.embedding_dim,
                    device=settings.embedding_device,
                    batch_size=settings.embedding_batch_size,
                )
            _EMBEDDERS[key] = emb
        return emb


def get_runtime_health_status(settings: Settings) -> tuple[str, str]:
    """Return (vector_store_status, embedder_status) for `/api/v1/health`."""
    indexes_dir = (settings.resolved_data_dir / "indexes").resolve()
    vs_key = (str(indexes_dir), settings.embedding_dim)
    emb_key = (
        settings.environment,
        settings.embedding_model,
        settings.embedding_dim,
        settings.embedding_device,
        settings.embedding_batch_size,
    )
    with _LOCK:
        store = _VECTOR_STORES.get(vs_key)
        vs_status = "ready" if (store is not None and len(store._indexes) > 0) else "not_loaded"
        emb = _EMBEDDERS.get(emb_key)
        if emb is None:
            emb_status = "not_loaded"
        elif isinstance(emb, SentenceTransformerEmbedder):
            emb_status = "loaded" if emb.is_loaded else "not_loaded"
        else:
            emb_status = "loaded"
    return vs_status, emb_status
