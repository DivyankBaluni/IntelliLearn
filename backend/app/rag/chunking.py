"""Page-aware text chunking with sentence boundaries and overlap (docs/05 §5.1)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.rag.cleaning import CleanedPage

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Chunk:
    """A single chunk ready for embedding and DB persistence."""

    content: str
    page_start: int
    page_end: int
    index: int
    word_count: int


@dataclass(frozen=True)
class _Segment:
    text: str
    page_no: int
    word_count: int
    para_break: bool


def _split_into_segments(pages: list[CleanedPage], max_words: int) -> list[_Segment]:
    segments: list[_Segment] = []
    for page in pages:
        if page.is_empty or not page.text.strip():
            continue
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", page.text.strip()) if p.strip()]
        for para_idx, para in enumerate(paragraphs):
            sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(para) if s.strip()]
            for sent_idx, sent in enumerate(sentences):
                words = sent.split()
                if not words:
                    continue
                is_para_start = para_idx > 0 and sent_idx == 0
                if len(words) <= max_words:
                    segments.append(
                        _Segment(
                            text=sent,
                            page_no=page.page_no,
                            word_count=len(words),
                            para_break=is_para_start,
                        )
                    )
                else:
                    # Oversized single sentence: split at word boundary
                    for start in range(0, len(words), max_words):
                        slice_words = words[start : start + max_words]
                        segments.append(
                            _Segment(
                                text=" ".join(slice_words),
                                page_no=page.page_no,
                                word_count=len(slice_words),
                                para_break=(is_para_start and start == 0),
                            )
                        )
    return segments


def _join_segments(segments: list[_Segment]) -> str:
    parts: list[str] = []
    for i, seg in enumerate(segments):
        if i == 0:
            parts.append(seg.text)
        elif seg.para_break:
            parts.append("\n\n" + seg.text)
        else:
            parts.append(" " + seg.text)
    return "".join(parts).strip()


def _build_overlap(segments: list[_Segment], overlap_words: int) -> list[_Segment]:
    if overlap_words <= 0 or not segments:
        return []
    selected: list[_Segment] = []
    total = 0
    for seg in reversed(segments):
        if total + seg.word_count <= overlap_words:
            selected.append(seg)
            total += seg.word_count
        else:
            break
    if not selected:
        # Take tail words of the last segment so overlap is preserved for long sentences
        last = segments[-1]
        tail_words = last.text.split()[-overlap_words:]
        if tail_words:
            selected.append(
                _Segment(
                    text=" ".join(tail_words),
                    page_no=last.page_no,
                    word_count=len(tail_words),
                    para_break=False,
                )
            )
    else:
        selected.reverse()
    return selected


def chunk_pages(
    pages: list[CleanedPage],
    *,
    target_words: int = 180,
    max_words: int = 220,
    overlap_words: int = 30,
) -> list[Chunk]:
    """Chunk cleaned pages respecting target/max bounds, sentence boundaries, and overlap."""
    if max_words < 1:
        raise ValueError("max_words must be >= 1")
    if target_words < 1 or target_words > max_words:
        raise ValueError("target_words must be in [1, max_words]")
    if overlap_words < 0 or overlap_words >= max_words:
        raise ValueError("overlap_words must be in [0, max_words)")

    segments = _split_into_segments(pages, max_words)
    if not segments:
        return []

    chunks: list[Chunk] = []
    current: list[_Segment] = []
    current_words = 0
    new_seg_count = 0

    def _emit_chunk() -> list[_Segment]:
        content = _join_segments(current)
        wc = len(content.split())
        chunks.append(
            Chunk(
                content=content,
                page_start=min(s.page_no for s in current),
                page_end=max(s.page_no for s in current),
                index=len(chunks),
                word_count=wc,
            )
        )
        return _build_overlap(current, overlap_words)

    for seg in segments:
        # Ensure overlap + new segment fits within max_words
        if current and new_seg_count == 0 and current_words + seg.word_count > max_words:
            while current and current_words + seg.word_count > max_words:
                dropped = current.pop(0)
                current_words -= dropped.word_count

        if current and new_seg_count > 0 and current_words + seg.word_count > max_words:
            overlap = _emit_chunk()
            # Ensure overlap + seg fits within max_words
            overlap_wc = sum(s.word_count for s in overlap)
            while overlap and overlap_wc + seg.word_count > max_words:
                dropped = overlap.pop(0)
                overlap_wc -= dropped.word_count
            current = overlap
            current_words = overlap_wc
            new_seg_count = 0

        current.append(seg)
        current_words += seg.word_count
        new_seg_count += 1

        if current_words >= target_words:
            overlap = _emit_chunk()
            current = overlap
            current_words = sum(s.word_count for s in overlap)
            new_seg_count = 0

    if current and new_seg_count > 0:
        _emit_chunk()

    return chunks
