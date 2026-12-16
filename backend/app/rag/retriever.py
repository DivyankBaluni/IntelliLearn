"""Course-scoped RAG retriever with threshold, diversity cap, and retry (docs/05 §5.3)."""

from __future__ import annotations

import math
import re
import uuid
from collections import Counter
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import MaterialStatus
from app.modules.courses.models import Course
from app.modules.materials.models import DocumentChunk, Material
from app.modules.topics.models import Topic
from app.rag.embedder import Embedder
from app.rag.vector_store import FaissVectorStore

_DIVERSITY_MAX_PER_MATERIAL = 3
_OVERFETCH_RETRY_CAP = 120
_LEXICAL_ROW_CAP = 2000
_LEXICAL_WEIGHT = 0.65
_TERM_RE = re.compile(r"[a-z0-9]{2,}")
_STOPWORDS = frozenset(
    {
        "about",
        "all",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "between",
        "by",
        "can",
        "compare",
        "contrast",
        "could",
        "describe",
        "difference",
        "differences",
        "differentiate",
        "does",
        "explain",
        "for",
        "from",
        "has",
        "have",
        "how",
        "in",
        "into",
        "is",
        "it",
        "not",
        "of",
        "on",
        "or",
        "should",
        "that",
        "the",
        "their",
        "them",
        "they",
        "this",
        "to",
        "versus",
        "vs",
        "was",
        "were",
        "what",
        "when",
        "which",
        "why",
        "will",
        "with",
        "would",
        "you",
    }
)


def _tokenize_terms(text: str) -> list[str]:
    return [tok for tok in _TERM_RE.findall(text.lower()) if tok not in _STOPWORDS]


def _compute_lexical_scores(
    rows: list[tuple[DocumentChunk, Material]],
    query_terms: list[str],
) -> dict[uuid.UUID, float]:
    """Compute normalized [0, 1] IDF-weighted lexical coverage scores for scoped chunks."""
    if not rows or not query_terms:
        return {}
    unique_q = list(dict.fromkeys(query_terms))
    doc_term_counts: list[tuple[uuid.UUID, Counter[str]]] = []
    df: Counter[str] = Counter()
    for chunk, _ in rows:
        counts = Counter(_tokenize_terms(chunk.content))
        doc_term_counts.append((chunk.id, counts))
        for term in unique_q:
            if counts.get(term, 0) > 0:
                df[term] += 1

    total_docs = len(rows)
    idf = {term: math.log((total_docs + 1.0) / (df.get(term, 0) + 1.0)) + 1.0 for term in unique_q}
    max_idf_sum = sum(idf.values())
    if max_idf_sum <= 0.0:
        return {}

    scores: dict[uuid.UUID, float] = {}
    for chunk_id, counts in doc_term_counts:
        matched_idf = 0.0
        tf_boost_sum = 0.0
        for term in unique_q:
            tf = counts.get(term, 0)
            if tf > 0:
                matched_idf += idf[term]
                tf_boost_sum += idf[term] * min(1.0, (1.0 + math.log(tf)) / (1.0 + math.log(3.0)))
        if matched_idf <= 0.0:
            continue
        coverage = matched_idf / max_idf_sum
        tf_ratio = tf_boost_sum / max_idf_sum
        scores[chunk_id] = min(1.0, 0.7 * coverage + 0.3 * tf_ratio)
    return scores


@dataclass(frozen=True)
class RetrievedChunk:
    """Single retrieved chunk with score, rank, label, and source metadata."""

    chunk_id: uuid.UUID
    material_id: uuid.UUID
    material_title: str
    topic_id: uuid.UUID
    page_start: int
    page_end: int
    word_count: int
    content: str
    score: float
    rank: int
    label: str


@dataclass(frozen=True)
class RetrievalResult:
    """Typed retrieval output returned to workflows."""

    chunks: list[RetrievedChunk]
    max_score: float
    scope: dict[str, Any]


class CourseRetriever:
    """Retrieves top-k relevant chunks strictly scoped to one authorised course."""

    def __init__(
        self,
        *,
        embedder: Embedder,
        vector_store: FaissVectorStore,
        settings: Settings,
    ) -> None:
        self._embedder = embedder
        self._vector_store = vector_store
        self._settings = settings

    def _topic_scoped_material_ids(
        self, db: Session, course_id: uuid.UUID, topic_id: uuid.UUID | None
    ) -> list[uuid.UUID]:
        if topic_id is None:
            return []
        topic = db.get(Topic, topic_id)
        if topic is None or topic.course_id != course_id:
            return []
        mids: set[uuid.UUID] = set()
        for entry in topic.source_pages or []:
            raw_mid = entry.get("material_id")
            if raw_mid:
                try:
                    mids.add(uuid.UUID(str(raw_mid)))
                except ValueError:
                    continue
        return list(mids)

    def retrieve(
        self,
        db: Session,
        *,
        course_id: uuid.UUID,
        query: str,
        topic_id: uuid.UUID | None = None,
        material_ids: list[uuid.UUID] | None = None,
        min_score: float | None = None,
        top_k: int | None = None,
    ) -> RetrievalResult:
        """Retrieve ranked, diverse, course-scoped chunks within the word budget."""
        course = db.get(Course, course_id)
        if course is None:
            return RetrievalResult(chunks=[], max_score=0.0, scope={"course_id": str(course_id)})

        course_key = (course.owner_id, course.id)
        effective_min_score = self._settings.retrieval_min_score if min_score is None else min_score
        effective_top_k = self._settings.retrieval_top_k if top_k is None else top_k
        candidates_k = self._settings.retrieval_candidates
        ready_materials_stmt = (
            select(func.count(func.distinct(Material.id)))
            .select_from(Material)
            .outerjoin(DocumentChunk, DocumentChunk.material_id == Material.id)
            .where(
                Material.course_id == course_id,
                Material.status == MaterialStatus.READY.value,
            )
        )
        if topic_id is not None:
            extra_mids = self._topic_scoped_material_ids(db, course_id, topic_id)
            topic_cond = (DocumentChunk.topic_id == topic_id) | (
                DocumentChunk.topic_id.is_(None) & (Material.topic_id == topic_id)
            )
            if extra_mids:
                topic_cond = topic_cond | Material.id.in_(extra_mids)
            ready_materials_stmt = ready_materials_stmt.where(topic_cond)
        ready_materials_in_scope = int(db.execute(ready_materials_stmt).scalar_one() or 0)
        single_material_scope = (
            material_ids is not None and len(material_ids) == 1
        ) or ready_materials_in_scope <= 1

        scope_meta: dict[str, Any] = {
            "course_id": str(course_id),
            "topic_id": str(topic_id) if topic_id is not None else None,
            "material_ids": [str(mid) for mid in material_ids] if material_ids else [],
            "min_score": effective_min_score,
            "top_k": effective_top_k,
        }

        total_in_index = self._vector_store.count(course_key)
        if total_in_index == 0:
            return RetrievalResult(chunks=[], max_score=0.0, scope=scope_meta)

        scoped_topic_mids = self._topic_scoped_material_ids(db, course_id, topic_id)
        query_vec = self._embedder.embed([query])
        hits = self._vector_store.search(course_key, query_vec, k=candidates_k)
        dense_matched = self._fetch_matching_rows(
            db,
            course_id=course_id,
            hits=hits,
            topic_id=topic_id,
            scoped_topic_mids=scoped_topic_mids,
            material_ids=material_ids,
        )

        # Over-fetch retry once when scoped filter reduces hits below top_k (docs/05 §5.3)
        has_narrow_filter = topic_id is not None or bool(material_ids)
        if (
            has_narrow_filter
            and len(dense_matched) < effective_top_k
            and total_in_index > candidates_k
        ):
            retry_k = min(total_in_index, _OVERFETCH_RETRY_CAP)
            hits = self._vector_store.search(course_key, query_vec, k=retry_k)
            dense_matched = self._fetch_matching_rows(
                db,
                course_id=course_id,
                hits=hits,
                topic_id=topic_id,
                scoped_topic_mids=scoped_topic_mids,
                material_ids=material_ids,
            )

        matched = self._merge_hybrid_scores(
            db,
            course_id=course_id,
            query=query,
            dense_matched=dense_matched,
            topic_id=topic_id,
            scoped_topic_mids=scoped_topic_mids,
            material_ids=material_ids,
        )

        max_score = max((score for _, _, score in matched), default=0.0)
        above_threshold = [
            (chunk, mat, score) for chunk, mat, score in matched if score >= effective_min_score
        ]

        # Apply diversity cap (max 3 per material unless single-material scoped) and top_k
        per_material_counts: dict[uuid.UUID, int] = {}
        selected: list[tuple[DocumentChunk, Material, float]] = []
        for chunk, mat, score in above_threshold:
            if not single_material_scope:
                cnt = per_material_counts.get(mat.id, 0)
                if cnt >= _DIVERSITY_MAX_PER_MATERIAL:
                    continue
                per_material_counts[mat.id] = cnt + 1
            selected.append((chunk, mat, score))
            if len(selected) >= effective_top_k:
                break

        # Enforce RAG_CONTEXT_MAX_WORDS budget (drop lowest-ranked chunks that overflow)
        word_budget = self._settings.rag_context_max_words
        used_words = 0
        final_chunks: list[RetrievedChunk] = []
        for chunk, mat, score in selected:
            if final_chunks and used_words + chunk.word_count > word_budget:
                continue
            rank = len(final_chunks) + 1
            final_chunks.append(
                RetrievedChunk(
                    chunk_id=chunk.id,
                    material_id=mat.id,
                    material_title=mat.title,
                    topic_id=mat.topic_id,
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    word_count=chunk.word_count,
                    content=chunk.content,
                    score=float(score),
                    rank=rank,
                    label=f"S{rank}",
                )
            )
            used_words += chunk.word_count

        return RetrievalResult(chunks=final_chunks, max_score=float(max_score), scope=scope_meta)

    def _scoped_chunk_stmt(
        self,
        *,
        course_id: uuid.UUID,
        topic_id: uuid.UUID | None,
        scoped_topic_mids: list[uuid.UUID] | None = None,
        material_ids: list[uuid.UUID] | None,
        vector_ids: list[int] | None = None,
    ) -> Any:
        stmt = (
            select(DocumentChunk, Material)
            .join(Material, Material.id == DocumentChunk.material_id)
            .where(
                DocumentChunk.course_id == course_id,
                Material.course_id == course_id,
                Material.status == MaterialStatus.READY.value,
            )
        )
        if vector_ids is not None:
            stmt = stmt.where(DocumentChunk.vector_id.in_(vector_ids))
        if topic_id is not None:
            cond = (DocumentChunk.topic_id == topic_id) | (
                DocumentChunk.topic_id.is_(None) & (Material.topic_id == topic_id)
            )
            if scoped_topic_mids:
                cond = cond | Material.id.in_(scoped_topic_mids)
            stmt = stmt.where(cond)
        if material_ids:
            stmt = stmt.where(Material.id.in_(material_ids))
        return stmt

    def _merge_hybrid_scores(
        self,
        db: Session,
        *,
        course_id: uuid.UUID,
        query: str,
        dense_matched: list[tuple[DocumentChunk, Material, float]],
        topic_id: uuid.UUID | None,
        scoped_topic_mids: list[uuid.UUID] | None = None,
        material_ids: list[uuid.UUID] | None,
    ) -> list[tuple[DocumentChunk, Material, float]]:
        query_terms = _tokenize_terms(query)
        if not query_terms:
            return dense_matched

        scoped_rows = list(
            db.execute(
                self._scoped_chunk_stmt(
                    course_id=course_id,
                    topic_id=topic_id,
                    scoped_topic_mids=scoped_topic_mids,
                    material_ids=material_ids,
                ).limit(_LEXICAL_ROW_CAP)
            ).all()
        )
        lexical_by_id = _compute_lexical_scores(
            [(row[0], row[1]) for row in scoped_rows],
            query_terms,
        )
        if not lexical_by_id:
            return dense_matched

        by_id: dict[uuid.UUID, tuple[DocumentChunk, Material, float]] = {
            chunk.id: (chunk, mat, float(score)) for chunk, mat, score in dense_matched
        }
        for chunk, mat in scoped_rows:
            lex = lexical_by_id.get(chunk.id, 0.0)
            if lex <= 0.0 and chunk.id not in by_id:
                continue
            existing = by_id.get(chunk.id)
            dense = max(0.0, min(1.0, existing[2])) if existing is not None else 0.0
            hybrid = 1.0 - (1.0 - dense) * (1.0 - _LEXICAL_WEIGHT * lex)
            by_id[chunk.id] = (chunk, mat, float(min(1.0, hybrid)))

        merged = list(by_id.values())
        merged.sort(key=lambda item: item[2], reverse=True)
        return merged

    def _fetch_matching_rows(
        self,
        db: Session,
        *,
        course_id: uuid.UUID,
        hits: list[tuple[int, float]],
        topic_id: uuid.UUID | None,
        scoped_topic_mids: list[uuid.UUID] | None = None,
        material_ids: list[uuid.UUID] | None,
    ) -> list[tuple[DocumentChunk, Material, float]]:
        if not hits:
            return []
        score_by_vid = dict(hits)
        vids = list(score_by_vid.keys())

        stmt = self._scoped_chunk_stmt(
            course_id=course_id,
            topic_id=topic_id,
            scoped_topic_mids=scoped_topic_mids,
            material_ids=material_ids,
            vector_ids=vids,
        )
        rows = db.execute(stmt).all()
        paired = [(chunk, mat, score_by_vid[int(chunk.vector_id)]) for chunk, mat in rows]
        paired.sort(key=lambda item: item[2], reverse=True)
        return paired
