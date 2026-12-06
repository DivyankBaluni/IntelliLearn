"""Unit and property-style tests for T-202: page-aware text chunking (docs/05 §5.1)."""

import pytest

from app.rag.chunking import chunk_pages
from app.rag.cleaning import CleanedPage


def _make_pages(word_counts: list[int], *, sentence_len: int = 12) -> list[CleanedPage]:
    pages: list[CleanedPage] = []
    word_idx = 0
    for page_no, wc in enumerate(word_counts, start=1):
        if wc == 0:
            pages.append(CleanedPage(page_no=page_no, text="", word_count=0, is_empty=True))
            continue
        sentences: list[str] = []
        remaining = wc
        while remaining > 0:
            take = min(sentence_len, remaining)
            tokens = [f"w{word_idx + i}" for i in range(take)]
            word_idx += take
            remaining -= take
            sentences.append(" ".join(tokens) + ".")
        text = " ".join(sentences)
        pages.append(CleanedPage(page_no=page_no, text=text, word_count=wc, is_empty=False))
    return pages


@pytest.mark.parametrize(
    ("page_word_counts", "target", "max_w", "overlap"),
    [
        ([30], 180, 220, 30),
        ([180, 180, 180], 180, 220, 30),
        ([50, 0, 250, 40, 300], 180, 220, 30),
        ([500], 100, 130, 20),
        ([40, 45, 50, 55, 60], 80, 110, 15),
    ],
)
def test_chunking_invariants_bounds_overlap_coverage_and_monotonic_pages(
    page_word_counts: list[int],
    target: int,
    max_w: int,
    overlap: int,
) -> None:
    pages = _make_pages(page_word_counts)
    chunks = chunk_pages(
        pages,
        target_words=target,
        max_words=max_w,
        overlap_words=overlap,
    )

    assert len(chunks) >= 1
    for i, ch in enumerate(chunks):
        assert ch.index == i
        assert 1 <= ch.word_count <= max_w
        assert ch.word_count == len(ch.content.split())
        assert 1 <= ch.page_start <= ch.page_end <= len(pages)
        if i > 0:
            prev = chunks[i - 1]
            assert ch.page_start >= prev.page_start
            # Overlap present between consecutive chunks
            prev_tail = set(prev.content.split()[-overlap:])
            curr_head = set(ch.content.split()[: max_w // 2])
            if overlap > 0:
                assert prev_tail & curr_head

    # Every token from non-empty pages appears in at least one chunk
    all_chunk_tokens = set(" ".join(c.content for c in chunks).split())
    for p in pages:
        if not p.is_empty:
            for tok in p.text.split():
                assert tok in all_chunk_tokens


def test_chunking_oversized_single_sentence_splits_within_max_words() -> None:
    long_sentence = " ".join(f"token{i}" for i in range(450)) + "."
    pages = [CleanedPage(page_no=1, text=long_sentence, word_count=450, is_empty=False)]
    chunks = chunk_pages(pages, target_words=180, max_words=220, overlap_words=30)

    assert len(chunks) >= 2
    assert all(1 <= c.word_count <= 220 for c in chunks)


def test_chunking_empty_document_returns_empty_list() -> None:
    pages = [
        CleanedPage(page_no=1, text="", word_count=0, is_empty=True),
        CleanedPage(page_no=2, text="   ", word_count=0, is_empty=True),
    ]
    assert chunk_pages(pages) == []
