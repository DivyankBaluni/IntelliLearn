"""Subprocess-isolated PDF validation (encryption, corruption, page count)."""

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from app.core.errors import ValidationFailedError

_PROBE_SCRIPT = """
import json, sys, pymupdf
path = sys.argv[1]
try:
    doc = pymupdf.open(path)
except Exception:
    print(json.dumps({"ok": False, "error": "pdf_corrupt"}))
    sys.exit(0)
try:
    if doc.is_encrypted or doc.needs_pass:
        print(json.dumps({"ok": False, "error": "pdf_encrypted"}))
    else:
        print(json.dumps({"ok": True, "pages": len(doc)}))
finally:
    doc.close()
"""


@dataclass(frozen=True)
class PdfProbeResult:
    page_count: int


def probe_pdf_in_subprocess(
    file_path: Path,
    *,
    max_pages: int,
    timeout_seconds: int,
) -> PdfProbeResult:
    """Validate PDF integrity, encryption, and page count in an isolated subprocess."""
    try:
        proc = subprocess.run(  # noqa: S603
            [sys.executable, "-c", _PROBE_SCRIPT, str(file_path)],
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValidationFailedError(
            "PDF validation timed out.",
            code="pdf_corrupt",
        ) from exc

    if proc.returncode != 0 or not proc.stdout.strip():
        raise ValidationFailedError(
            "Uploaded PDF is corrupt or unreadable.",
            code="pdf_corrupt",
        )

    try:
        data = json.loads(proc.stdout.strip().splitlines()[-1])
    except json.JSONDecodeError as exc:
        raise ValidationFailedError(
            "Uploaded PDF is corrupt or unreadable.",
            code="pdf_corrupt",
        ) from exc

    if not data.get("ok"):
        err = data.get("error", "pdf_corrupt")
        msg = (
            "Encrypted or password-protected PDFs are not supported."
            if err == "pdf_encrypted"
            else "Uploaded PDF is corrupt or unreadable."
        )
        raise ValidationFailedError(msg, code=str(err))

    pages = int(data.get("pages", 0))
    if pages <= 0:
        raise ValidationFailedError("Uploaded PDF contains no pages.", code="pdf_corrupt")
    if pages > max_pages:
        raise ValidationFailedError(
            f"PDF exceeds maximum allowed page count ({max_pages}).",
            code="pdf_too_many_pages",
        )
    return PdfProbeResult(page_count=pages)
