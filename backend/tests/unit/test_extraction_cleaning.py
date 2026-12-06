"""Unit tests for T-201: PDF extraction and deterministic cleaning (docs/05 §5.1)."""

from pathlib import Path

import pytest

from app.rag.cleaning import clean_pages
from app.rag.extraction import ExtractionError, PageText, TextBlock, extract_pdf_in_subprocess
from tests.fixtures.pdf_factory import (
    make_header_footer_pdf,
    make_image_only_pdf,
    make_simple_10p_pdf,
)


def test_extract_and_clean_simple_10p_preserves_pages_and_content(tmp_path: Path) -> None:
    pdf_path = make_simple_10p_pdf(tmp_path / "simple_10p.pdf")
    result = extract_pdf_in_subprocess(pdf_path, max_pages=50, timeout_seconds=30)

    assert result.page_count == 10
    assert result.truncated is False
    assert len(result.pages) == 10

    cleaned = clean_pages(result.pages)
    assert cleaned.total_words >= 50
    page4 = cleaned.pages[3]
    assert page4.page_no == 4
    assert not page4.is_empty
    assert "four necessary conditions for deadlock" in page4.text


def test_cleaning_dehyphenates_removes_headers_footers_and_preserves_lists_code(
    tmp_path: Path,
) -> None:
    pdf_path = make_header_footer_pdf(tmp_path / "header_footer.pdf", pages=4)
    result = extract_pdf_in_subprocess(pdf_path, max_pages=50, timeout_seconds=30)
    cleaned = clean_pages(result.pages)

    assert cleaned.total_words >= 50
    for page in cleaned.pages:
        assert "CS301 Operating Systems Notes" not in page.text
        assert f"Page {page.page_no} of 4" not in page.text
        assert "Synchronization" in page.text
        assert "Synchroniza-" not in page.text
        assert f"- Keep critical sections short (rule {page.page_no})" in page.text


def test_cleaning_handles_nfkc_control_chars_and_short_pages() -> None:
    pages = [
        PageText(
            page_no=1,
            blocks=[
                TextBlock(
                    x0=0.0,
                    y0=10.0,
                    x1=100.0,
                    y1=20.0,
                    text="ﬁle\x00\x07 sys-\ntem\n   \n42\n",
                )
            ],
        ),
        PageText(
            page_no=2,
            blocks=[TextBlock(x0=0.0, y0=10.0, x1=100.0, y1=20.0, text="Tiny")],
        ),
    ]
    cleaned = clean_pages(pages)
    assert cleaned.pages[0].is_empty is True
    assert cleaned.pages[1].is_empty is True
    assert cleaned.total_words == 0


def test_image_only_pdf_yields_empty_pages_and_low_word_count(tmp_path: Path) -> None:
    pdf_path = make_image_only_pdf(tmp_path / "image_only.pdf", pages=3)
    result = extract_pdf_in_subprocess(pdf_path, max_pages=50, timeout_seconds=30)
    assert result.page_count == 3

    cleaned = clean_pages(result.pages)
    assert all(p.is_empty for p in cleaned.pages)
    assert cleaned.total_words == 0


def test_extraction_missing_file_raises_pdf_corrupt(tmp_path: Path) -> None:
    with pytest.raises(ExtractionError) as exc_info:
        extract_pdf_in_subprocess(tmp_path / "missing.pdf", max_pages=50, timeout_seconds=10)
    assert exc_info.value.code == "pdf_corrupt"
