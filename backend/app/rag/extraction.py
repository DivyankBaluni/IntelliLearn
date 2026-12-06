"""Subprocess-isolated PDF text extraction using PyMuPDF (docs/05 §5.1, docs/07 §4.3)."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

_CHARS_PER_PAGE_CAP = 20_000

_EXTRACT_SCRIPT = """
import json
import sys
import pymupdf

path = sys.argv[1]
max_pages = int(sys.argv[2])
max_chars = int(sys.argv[3])

try:
    doc = pymupdf.open(path)
except Exception:
    print(json.dumps({"ok": False, "error": "pdf_corrupt"}))
    sys.exit(0)

try:
    if doc.is_encrypted or doc.needs_pass:
        print(json.dumps({"ok": False, "error": "pdf_encrypted"}))
        sys.exit(0)

    page_count = len(doc)
    if page_count <= 0:
        print(json.dumps({"ok": False, "error": "pdf_corrupt"}))
        sys.exit(0)

    if page_count > max_pages:
        print(json.dumps({"ok": False, "error": "pdf_too_many_pages", "page_count": page_count}))
        sys.exit(0)

    pages = []
    total_chars = 0
    truncated = False

    for idx in range(page_count):
        page = doc[idx]
        raw_blocks = page.get_text("blocks") or []
        text_blocks = [b for b in raw_blocks if len(b) >= 7 and b[6] == 0 and str(b[4]).strip()]
        text_blocks.sort(key=lambda b: (round(float(b[1]), 2), round(float(b[0]), 2)))

        blocks_out = []
        for b in text_blocks:
            block_text = str(b[4])
            if total_chars + len(block_text) > max_chars:
                remaining = max(0, max_chars - total_chars)
                if remaining > 0:
                    blocks_out.append(
                        {
                            "x0": float(b[0]),
                            "y0": float(b[1]),
                            "x1": float(b[2]),
                            "y1": float(b[3]),
                            "text": block_text[:remaining],
                        }
                    )
                    total_chars += remaining
                truncated = True
                break
            blocks_out.append(
                {
                    "x0": float(b[0]),
                    "y0": float(b[1]),
                    "x1": float(b[2]),
                    "y1": float(b[3]),
                    "text": block_text,
                }
            )
            total_chars += len(block_text)

        pages.append({"page_no": idx + 1, "blocks": blocks_out})
        if truncated:
            break

    print(
        json.dumps(
            {
                "ok": True,
                "page_count": page_count,
                "truncated": truncated,
                "pages": pages,
            }
        )
    )
finally:
    doc.close()
"""


class ExtractionError(Exception):
    """Controlled PDF extraction error mapped to MaterialErrorCode values."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class TextBlock:
    """Single positioned text block extracted from a PDF page."""

    x0: float
    y0: float
    x1: float
    y1: float
    text: str


@dataclass(frozen=True)
class PageText:
    """Extracted text blocks for a single 1-based PDF page."""

    page_no: int
    blocks: list[TextBlock]


@dataclass(frozen=True)
class ExtractionResult:
    """Result of subprocess-isolated PDF extraction."""

    pages: list[PageText]
    page_count: int
    truncated: bool = False


def extract_pdf_in_subprocess(
    file_path: Path,
    *,
    max_pages: int = 500,
    timeout_seconds: int = 120,
) -> ExtractionResult:
    """Extract positioned text blocks per page from a PDF in an isolated subprocess."""
    if not file_path.is_file():
        raise ExtractionError("pdf_corrupt", "PDF file does not exist or is unreadable.")

    max_chars = max_pages * _CHARS_PER_PAGE_CAP

    try:
        proc = subprocess.run(  # noqa: S603
            [
                sys.executable,
                "-c",
                _EXTRACT_SCRIPT,
                str(file_path),
                str(max_pages),
                str(max_chars),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ExtractionError(
            "extraction_timeout",
            f"PDF extraction exceeded timeout of {timeout_seconds}s.",
        ) from exc

    if proc.returncode != 0 or not proc.stdout.strip():
        raise ExtractionError("pdf_corrupt", "Uploaded PDF is corrupt or unreadable.")

    try:
        payload = json.loads(proc.stdout.strip().splitlines()[-1])
    except json.JSONDecodeError as exc:
        raise ExtractionError("pdf_corrupt", "Uploaded PDF is corrupt or unreadable.") from exc

    if not payload.get("ok"):
        err_code = str(payload.get("error") or "pdf_corrupt")
        if err_code == "pdf_encrypted":
            raise ExtractionError(
                "pdf_encrypted",
                "Encrypted or password-protected PDFs are not supported.",
            )
        if err_code == "pdf_too_many_pages":
            raise ExtractionError(
                "pdf_too_many_pages",
                f"PDF exceeds maximum allowed page count ({max_pages}).",
            )
        raise ExtractionError("pdf_corrupt", "Uploaded PDF is corrupt or unreadable.")

    pages: list[PageText] = []
    for raw_page in payload.get("pages", []):
        blocks = [
            TextBlock(
                x0=float(b["x0"]),
                y0=float(b["y0"]),
                x1=float(b["x1"]),
                y1=float(b["y1"]),
                text=str(b["text"]),
            )
            for b in raw_page.get("blocks", [])
        ]
        pages.append(PageText(page_no=int(raw_page["page_no"]), blocks=blocks))

    return ExtractionResult(
        pages=pages,
        page_count=int(payload.get("page_count", len(pages))),
        truncated=bool(payload.get("truncated", False)),
    )
