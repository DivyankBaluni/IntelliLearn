"""Deterministic PDF text cleaning rules (docs/05_AI_LLM_RAG_AGENTS.md §5.1)."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from app.rag.extraction import PageText, TextBlock

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_DEHYPHEN_RE = re.compile(r"([A-Za-z])-\n([A-Za-z])")
_BARE_PAGE_NUM_RE = re.compile(
    r"^(?:page\s+\d+(?:\s*(?:/|of)\s*\d+)?|\d+\s*/\s*\d+|-\s*\d+\s*-|\d{1,4})$",
    re.IGNORECASE,
)
_LIST_ITEM_RE = re.compile(r"^(?:[-*•▪◦]|\d{1,3}[.)]|[A-Za-z][.)])\s+")
_CODE_LINE_RE = re.compile(r"^(?:\t| {2,})\S")
_MULTI_SPACE_RE = re.compile(r"[ ]{2,}")
_VERTICAL_PARAGRAPH_GAP = 14.0
_MIN_PAGE_CHARS = 20


@dataclass(frozen=True)
class CleanedPage:
    """Cleaned text for a single 1-based page."""

    page_no: int
    text: str
    word_count: int
    is_empty: bool


@dataclass(frozen=True)
class CleanedDocument:
    """Cleaned document across all pages."""

    pages: list[CleanedPage]
    total_words: int


def _normalize_line(line: str) -> str:
    line = unicodedata.normalize("NFKC", line)
    line = _CONTROL_CHARS_RE.sub("", line)
    return line.rstrip()


def _detect_repeated_headers_footers(pages: list[PageText]) -> set[str]:
    """Find short (<12 words) lines appearing on >= 50% of pages (at least 2 pages)."""
    if len(pages) < 2:
        return set()

    threshold = max(2, math.ceil(len(pages) * 0.5))
    page_line_counts: Counter[str] = Counter()

    for page in pages:
        seen_on_page: set[str] = set()
        for block in page.blocks:
            for raw_line in block.text.splitlines():
                norm = _MULTI_SPACE_RE.sub(" ", _normalize_line(raw_line).strip())
                if norm and len(norm.split()) < 12:
                    seen_on_page.add(norm)
        for line in seen_on_page:
            page_line_counts[line] += 1

    return {line for line, cnt in page_line_counts.items() if cnt >= threshold}


def _is_list_or_code(line: str) -> bool:
    return bool(_LIST_ITEM_RE.match(line.lstrip()) or _CODE_LINE_RE.match(line))


def _clean_block_lines(
    block: TextBlock,
    repeated_lines: set[str],
) -> list[str]:
    raw_text = unicodedata.normalize("NFKC", block.text)
    raw_text = _CONTROL_CHARS_RE.sub("", raw_text)
    raw_text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    raw_text = _DEHYPHEN_RE.sub(r"\1\2", raw_text)

    kept_lines: list[str] = []
    for raw_line in raw_text.split("\n"):
        line = raw_line.rstrip()
        stripped = _MULTI_SPACE_RE.sub(" ", line.strip())
        if not stripped:
            kept_lines.append("")
            continue
        if stripped in repeated_lines or _BARE_PAGE_NUM_RE.match(stripped):
            continue
        if _CODE_LINE_RE.match(line):
            kept_lines.append(line)
        else:
            kept_lines.append(stripped)

    return kept_lines


def _join_block_paragraphs(lines: list[str]) -> str:
    """Join soft-wrapped lines into paragraphs while preserving blank lines, lists, and code."""
    paragraphs: list[str] = []
    current_parts: list[str] = []

    def _flush() -> None:
        if current_parts:
            paragraphs.append(" ".join(current_parts))
            current_parts.clear()

    for line in lines:
        if not line:
            _flush()
            continue
        if _is_list_or_code(line):
            _flush()
            paragraphs.append(line)
            continue
        if current_parts and current_parts[-1].endswith("-"):
            # Handle residual word hyphenation at soft wrap if any
            current_parts.append(line)
        else:
            current_parts.append(line)

    _flush()
    return "\n\n".join(paragraphs)


def clean_pages(pages: list[PageText]) -> CleanedDocument:
    """Apply deterministic cleaning rules to extracted PDF pages (docs/05 §5.1)."""
    repeated_lines = _detect_repeated_headers_footers(pages)
    cleaned_pages: list[CleanedPage] = []
    total_words = 0

    for page in pages:
        block_texts: list[str] = []
        prev_y1: float | None = None

        for block in page.blocks:
            lines = _clean_block_lines(block, repeated_lines)
            block_str = _join_block_paragraphs(lines).strip()
            if not block_str:
                continue

            if (
                block_texts
                and prev_y1 is not None
                and (block.y0 - prev_y1) > _VERTICAL_PARAGRAPH_GAP
            ):
                block_texts.append(block_str)
            elif block_texts:
                # Join adjacent blocks if vertical gap is small and neither is list/code
                last = block_texts[-1]
                if not _is_list_or_code(last.splitlines()[-1]) and not _is_list_or_code(
                    block_str.splitlines()[0]
                ):
                    block_texts[-1] = f"{last} {block_str}"
                else:
                    block_texts.append(block_str)
            else:
                block_texts.append(block_str)

            prev_y1 = block.y1

        page_text = "\n\n".join(block_texts).strip()
        if len(page_text) < _MIN_PAGE_CHARS:
            cleaned_pages.append(
                CleanedPage(page_no=page.page_no, text="", word_count=0, is_empty=True)
            )
            continue

        words = len(page_text.split())
        total_words += words
        cleaned_pages.append(
            CleanedPage(page_no=page.page_no, text=page_text, word_count=words, is_empty=False)
        )

    return CleanedDocument(pages=cleaned_pages, total_words=total_words)
