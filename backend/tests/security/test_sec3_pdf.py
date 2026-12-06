"""SEC-3: PDF extraction isolation, error codes, page limits, and timeout enforcement."""

import subprocess
from pathlib import Path

import pytest

from app.rag.extraction import ExtractionError, extract_pdf_in_subprocess
from tests.fixtures.pdf_factory import (
    make_corrupt_pdf,
    make_encrypted_pdf,
    make_many_pages_pdf,
    make_simple_10p_pdf,
)


def test_sec3_encrypted_pdf_rejected(tmp_path: Path) -> None:
    pdf_path = make_encrypted_pdf(tmp_path / "encrypted.pdf")
    with pytest.raises(ExtractionError) as exc_info:
        extract_pdf_in_subprocess(pdf_path, max_pages=500, timeout_seconds=30)
    assert exc_info.value.code == "pdf_encrypted"


def test_sec3_corrupt_pdf_rejected(tmp_path: Path) -> None:
    pdf_path = make_corrupt_pdf(tmp_path / "corrupt.pdf")
    with pytest.raises(ExtractionError) as exc_info:
        extract_pdf_in_subprocess(pdf_path, max_pages=500, timeout_seconds=30)
    assert exc_info.value.code == "pdf_corrupt"


def test_sec3_600_page_pdf_rejected_by_page_limit(tmp_path: Path) -> None:
    pdf_path = make_many_pages_pdf(tmp_path / "600p.pdf", page_count=600)
    with pytest.raises(ExtractionError) as exc_info:
        extract_pdf_in_subprocess(pdf_path, max_pages=500, timeout_seconds=30)
    assert exc_info.value.code == "pdf_too_many_pages"


def test_sec3_extraction_timeout_kills_subprocess(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pdf_path = make_simple_10p_pdf(tmp_path / "simple.pdf")

    def _raise_timeout(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(cmd="python", timeout=1)

    monkeypatch.setattr(subprocess, "run", _raise_timeout)

    with pytest.raises(ExtractionError) as exc_info:
        extract_pdf_in_subprocess(pdf_path, max_pages=500, timeout_seconds=1)
    assert exc_info.value.code == "extraction_timeout"
