"""Study Partner answer schema and domain validator (docs/05 §4.1)."""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field

from app.core.logging import get_logger

logger = get_logger(__name__)

_MAX_ANSWER_CHARS = 4000
_INLINE_CITATION_RE = re.compile(r"\[(S\d+)\]")
_UNGROUNDED_NOTICE = "\n\nNote: No verified course source was cited for this response."
_COMPARISON_INTENT_RE = re.compile(
    r"\b(compare|comparison|differentiate|differences?|distinguish|contrast|versus|vs\.?)\b",
    re.IGNORECASE,
)
_TABLE_SEP_RE = re.compile(r"^\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?$")


def is_comparison_question(query: str) -> bool:
    """Return True when the user query expresses comparison/differentiation intent."""
    return bool(_COMPARISON_INTENT_RE.search(query))


def has_markdown_table(text: str) -> bool:
    """Return True if text contains a Markdown table with header, separator, and >=2 data rows."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for idx in range(len(lines) - 3):
        header = lines[idx]
        sep = lines[idx + 1]
        if (
            header.startswith("|")
            and "|" in header[1:]
            and _TABLE_SEP_RE.match(sep)
            and lines[idx + 2].startswith("|")
            and lines[idx + 3].startswith("|")
        ):
            return True
    return False


def validate_comparison_table(output: QAOutput, *, require_if_grounded: bool = True) -> QAOutput:
    """Ensure grounded (or general-knowledge) comparison answers include a Markdown table."""
    if require_if_grounded and not output.grounded:
        return output
    if not has_markdown_table(output.answer):
        raise ValueError(
            "Comparison question must include a Markdown comparison table "
            "(| Aspect | Concept A | Concept B |) with at least 2 data rows."
        )
    return output


class QAOutput(BaseModel):
    """Structured output contract for `qa_v1`, `explain_v1`, and `qa_general_v1`."""

    model_config = ConfigDict(extra="forbid")

    answer: str = Field(min_length=1)
    grounded: bool
    used_sources: list[str] = Field(default_factory=list)


def validate_qa_output(output: QAOutput, *, valid_labels: set[str]) -> QAOutput:
    """Sanitise used_sources, strip unknown inline [S#] markers, and enforce grounding/length."""
    kept_sources: list[str] = []
    seen: set[str] = set()
    unknown_count = 0

    for label in output.used_sources:
        cleaned = label.strip()
        if cleaned in valid_labels:
            if cleaned not in seen:
                kept_sources.append(cleaned)
                seen.add(cleaned)
        else:
            unknown_count += 1

    if unknown_count > 0:
        logger.warning(
            "answer_validator_removed_unknown_sources",
            unknown_count=unknown_count,
            kept_count=len(kept_sources),
        )

    def _replace_marker(match: re.Match[str]) -> str:
        lbl = match.group(1)
        return match.group(0) if lbl in valid_labels else ""

    answer = _INLINE_CITATION_RE.sub(_replace_marker, output.answer).strip()
    grounded = output.grounded

    if grounded and not kept_sources:
        grounded = False
        if _UNGROUNDED_NOTICE.strip() not in answer:
            answer = f"{answer}{_UNGROUNDED_NOTICE}"

    if len(answer) > _MAX_ANSWER_CHARS:
        suffix = "... [truncated]"
        answer = answer[: _MAX_ANSWER_CHARS - len(suffix)].rstrip() + suffix

    if not answer:
        answer = "No answer could be generated from the provided materials."
        grounded = False

    return QAOutput(answer=answer, grounded=grounded, used_sources=kept_sources)
