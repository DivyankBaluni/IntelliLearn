"""Document structure analysis, topic classification, and material exam-evidence (Stage 2)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from app.ai.llm.base import ChatMessage, LLMError, LLMProvider
from app.ai.llm.structured import parse_and_validate
from app.ai.prompts.loader import render_prompt
from app.rag.cleaning import CleanedPage

_NUMBERED_HEADING_RE = re.compile(
    r"^(?:chapter|unit|module|section|part|topic)?\s*"
    r"(?P<num>\d+(?:\.\d+){0,2})[\s.):\-]+(?P<title>[A-Za-z][^\n]{2,90})$",
    re.IGNORECASE,
)
_LABELLED_HEADING_RE = re.compile(
    r"^(?:chapter|unit|module|section|part|topic)\s*(?:[IVXLC]+|\d+|[A-Z])?\s*[:\-]\s*(?P<title>[A-Za-z][^\n]{2,90})$",
    re.IGNORECASE,
)
_MINOR_TITLE_WORDS = frozenset(
    {"a", "an", "and", "as", "at", "by", "for", "in", "of", "on", "or", "the", "to", "vs"}
)
_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "into",
        "using",
        "based",
        "introduction",
        "overview",
        "notes",
        "lecture",
        "slide",
        "page",
        "chapter",
        "unit",
        "section",
        "module",
        "part",
        "general",
    }
)
_EXAM_SIGNAL_WORDS = (
    "definition",
    "define",
    "theorem",
    "formula",
    "equation",
    "algorithm",
    "example",
    "important",
    "exam",
    "compare",
    "difference",
    "advantage",
    "disadvantage",
    "complexity",
    "deadlock",
    "scheduling",
)
_COMPLEX_INDICATORS = (
    "proof",
    "theorem",
    "algorithm",
    "synchronization",
    "concurrency",
    "deadlock",
    "optimization",
    "virtual memory",
    "paging",
    "protocol",
    "architecture",
    "complexity",
    "derivation",
)
_FOUNDATIONAL_INDICATORS = (
    "introduction",
    "overview",
    "basics",
    "fundamentals",
    "concepts",
    "terminology",
    "types",
    "components",
    "history",
)


@dataclass(frozen=True)
class ExtractedSection:
    """A detected heading/section with page provenance and text."""

    title: str
    parent_title: str | None
    pages: tuple[int, ...]
    text: str
    is_dedicated_heading: bool = True


@dataclass(frozen=True)
class ClassifiedTopic:
    """Structured topic intelligence ready for persistence and deduplication."""

    title: str
    description: str
    parent_title: str | None
    complexity: str
    importance_score: float
    estimated_minutes: int
    confidence: float
    classification_status: str
    key_concepts: tuple[str, ...]
    pages: tuple[int, ...]
    snippet: str
    prerequisite_titles: tuple[str, ...]
    material_exam_evidence: dict[str, object] = field(default_factory=dict)


class _LLMTopicItem(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=600)
    parent_title: str | None = Field(default=None, max_length=120)
    key_concepts: list[str] = Field(default_factory=list, max_length=8)
    complexity: str = Field(default="medium")
    estimated_minutes: int = Field(default=45, ge=10, le=300)
    prerequisite_titles: list[str] = Field(default_factory=list, max_length=6)
    pages: list[int] = Field(default_factory=list, max_length=100)
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)


class _LLMTopicPayload(BaseModel):
    topics: list[_LLMTopicItem] = Field(min_length=1, max_length=18)


def normalize_topic_key(title: str) -> str:
    """Normalize a topic title for duplicate detection and matching."""
    cleaned = re.sub(
        r"^(?:chapter|unit|module|section|part|topic)?\s*\d+(?:\.\d+)*[\s.:\-]+",
        "",
        title.strip(),
        flags=re.IGNORECASE,
    )
    tokens = [t for t in re.findall(r"[a-z0-9]+", cleaned.lower()) if t]
    norm_tokens = [
        t[:-1] if len(t) > 4 and t.endswith("s") and not t.endswith("ss") else t for t in tokens
    ]
    return " ".join(norm_tokens)


def topic_similarity(title_a: str, title_b: str) -> float:
    """Return normalized token Jaccard similarity in [0.0, 1.0]."""
    key_a = normalize_topic_key(title_a)
    key_b = normalize_topic_key(title_b)
    if not key_a or not key_b:
        return 0.0
    if key_a == key_b:
        return 1.0
    set_a = {t for t in key_a.split() if t not in _STOPWORDS} or set(key_a.split())
    set_b = {t for t in key_b.split() if t not in _STOPWORDS} or set(key_b.split())
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def _clean_heading_title(raw: str) -> str:
    cleaned = re.sub(r"\s+", " ", raw).strip(" .:-_\t")
    if cleaned.isupper() and len(cleaned) > 4:
        cleaned = cleaned.title()
    return cleaned[:120]


def _looks_like_heading(line: str) -> tuple[str | None, bool]:
    """Return (heading_title, is_sub_heading) if line looks like a document heading."""
    s = line.strip()
    if len(s) < 3 or len(s) > 95:
        return None, False
    if s.endswith((".", "?", ";", ",")):
        return None, False

    m_num = _NUMBERED_HEADING_RE.match(s)
    if m_num:
        num = m_num.group("num")
        title = _clean_heading_title(m_num.group("title"))
        if len(title) >= 3 and any(c.isalpha() for c in title):
            return title, ("." in num)

    m_lbl = _LABELLED_HEADING_RE.match(s)
    if m_lbl:
        title = _clean_heading_title(m_lbl.group("title"))
        if len(title) >= 3:
            return title, False

    if s.startswith("#"):
        title = _clean_heading_title(s.lstrip("#").strip())
        if len(title) >= 3:
            return title, s.startswith("##")

    if s.endswith(":") and 1 <= len(s.split()) <= 6:
        candidate = _clean_heading_title(s[:-1])
        if (
            len(candidate) >= 4
            and candidate[0].isupper()
            and any(w.lower() not in _STOPWORDS for w in candidate.split())
        ):
            return candidate, False

    words = s.split()
    if (
        len(words) == 1
        and 4 <= len(s) <= 32
        and s[0].isupper()
        and s.isalpha()
        and s.lower() not in _STOPWORDS
    ):
        return _clean_heading_title(s), False

    if (
        2 <= len(words) <= 9
        and not s[0].islower()
        and (
            s.isupper()
            or all(
                w[0].isupper() or w.lower() in _MINOR_TITLE_WORDS for w in words if w[0].isalpha()
            )
        )
        and any(w.lower() not in _STOPWORDS and w.lower() not in _MINOR_TITLE_WORDS for w in words)
    ):
        return _clean_heading_title(s), False

    return None, False


def _derive_fallback_title(text: str, page_number: int) -> str | None:
    """Extract a meaningful concept phrase from unstructured text (never 'General')."""
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", text)
    freq: dict[str, int] = {}
    first_order: dict[str, int] = {}
    for idx, tok in enumerate(tokens):
        low = tok.lower()
        if low in _STOPWORDS or low in _MINOR_TITLE_WORDS or len(low) < 4:
            continue
        freq[low] = freq.get(low, 0) + 1
        first_order.setdefault(low, idx)

    if len(freq) < 4:
        return None

    # Prefer top repeated domain concepts; fall back to first meaningful noun-like terms
    ranked = sorted(freq.items(), key=lambda kv: (-kv[1], first_order[kv[0]]))
    chosen = [w.title() for w, _ in ranked[:3]]
    if len(chosen) >= 2:
        return " ".join(chosen[:3])[:80]
    return f"{chosen[0]} Concepts"[:80] if chosen else None


def extract_document_structure(pages: list[CleanedPage]) -> list[ExtractedSection]:
    """Identify headings, sections, and page ranges from cleaned document pages."""
    sections: list[ExtractedSection] = []
    current_title: str | None = None
    current_parent: str | None = None
    last_top_heading: str | None = None
    current_is_heading = True
    current_pages: list[int] = []
    current_lines: list[str] = []

    def _flush() -> None:
        if current_title and current_lines:
            sections.append(
                ExtractedSection(
                    title=current_title,
                    parent_title=current_parent,
                    pages=tuple(sorted(set(current_pages))),
                    text="\n".join(current_lines).strip(),
                    is_dedicated_heading=current_is_heading,
                )
            )

    for page in pages:
        for raw_line in page.text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            heading, is_sub = _looks_like_heading(line)
            if heading is not None:
                _flush()
                if (
                    is_sub
                    and last_top_heading
                    and normalize_topic_key(last_top_heading) != normalize_topic_key(heading)
                ):
                    current_parent = last_top_heading
                else:
                    current_parent = None
                    last_top_heading = heading
                current_title = heading
                current_is_heading = True
                current_pages = [page.page_no]
                current_lines = []
            else:
                if current_title is None:
                    fallback = _derive_fallback_title(line, page.page_no)
                    current_title = fallback or "__unstructured__"
                    current_is_heading = False
                    current_pages = [page.page_no]
                    current_lines = [line]
                else:
                    current_pages.append(page.page_no)
                    current_lines.append(line)

    _flush()
    resolved: list[ExtractedSection] = []
    for sec in sections:
        if sec.title == "__unstructured__":
            derived = _derive_fallback_title(sec.text, sec.pages[0] if sec.pages else 1)
            if derived is None:
                continue
            resolved.append(
                ExtractedSection(
                    title=derived,
                    parent_title=sec.parent_title,
                    pages=sec.pages,
                    text=sec.text,
                    is_dedicated_heading=False,
                )
            )
        else:
            resolved.append(sec)
    return resolved


def _extract_key_concepts(text: str, title: str) -> tuple[str, ...]:
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", text)
    freq: dict[str, int] = {}
    title_words = set(normalize_topic_key(title).split())
    for tok in tokens:
        low = tok.lower()
        if low in _STOPWORDS or low in title_words or len(low) < 4:
            continue
        freq[tok] = freq.get(tok, 0) + 1
    ranked = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0].lower()))
    seen: set[str] = set()
    out: list[str] = []
    for word, _ in ranked:
        low = word.lower()
        if low not in seen:
            seen.add(low)
            out.append(word)
        if len(out) >= 5:
            break
    return tuple(out)


def _estimate_complexity(title: str, text: str) -> str:
    combined = f"{title} {text[:1200]}".lower()
    if any(k in combined for k in _COMPLEX_INDICATORS):
        return "high"
    if any(k in combined for k in _FOUNDATIONAL_INDICATORS):
        return "low"
    word_count = len(text.split())
    if word_count > 450:
        return "high"
    if word_count < 140:
        return "low"
    return "medium"


def _compute_material_exam_evidence(
    *,
    title: str,
    text: str,
    pages: tuple[int, ...],
    total_pages: int,
    is_dedicated_heading: bool,
) -> tuple[float, dict[str, object]]:
    """Compute Channel A (uploaded-material) exam relevance score and explainable signals."""
    lowered = text.lower()
    signals: list[str] = []
    score = 0.25

    if is_dedicated_heading:
        score += 0.20
        signals.append("Dedicated section/heading in uploaded notes")

    page_coverage = len(pages) / max(1, total_pages)
    if len(pages) >= 2 or page_coverage >= 0.15:
        score += 0.20
        signals.append(f"Spans {len(pages)} page(s) ({round(page_coverage * 100)}% of material)")

    title_terms = [t for t in normalize_topic_key(title).split() if t not in _STOPWORDS]
    mentions = sum(lowered.count(term) for term in title_terms) if title_terms else 0
    if mentions >= 3:
        score += 0.15
        signals.append(f"Repeated concept emphasis ({mentions} mentions)")

    matched_markers = [w for w in _EXAM_SIGNAL_WORDS if w in lowered]
    if matched_markers:
        score += min(0.20, 0.05 * len(matched_markers))
        signals.append(
            "Contains definitions, formulas, or exam markers: " + ", ".join(matched_markers[:4])
        )

    final_score = round(min(1.0, score), 3)
    evidence: dict[str, object] = {
        "score": final_score,
        "signals": signals,
        "occurrences": mentions,
        "page_count": len(pages),
        "dedicated_section": is_dedicated_heading,
        "has_definitions_or_formulas": bool(matched_markers),
    }
    return final_score, evidence


def _deterministic_classify(
    pages: list[CleanedPage],
    sections: list[ExtractedSection],
    *,
    material_title: str,
) -> list[ClassifiedTopic]:
    total_pages = max(1, len(pages))
    if not sections:
        combined_text = " ".join(p.text for p in pages).strip()
        if not combined_text:
            return []
        title = _derive_fallback_title(combined_text, 1)
        if title is None:
            return []
        sections = [
            ExtractedSection(
                title=title,
                parent_title=None,
                pages=tuple(p.page_no for p in pages),
                text=combined_text,
                is_dedicated_heading=False,
            )
        ]

    grouped: dict[str, list[ExtractedSection]] = {}
    for sec in sections:
        key = normalize_topic_key(sec.title) or sec.title.lower()
        grouped.setdefault(key, []).append(sec)

    results: list[ClassifiedTopic] = []
    previous_root_title: str | None = None
    for _, sec_list in list(grouped.items())[:15]:
        primary = sec_list[0]
        merged_text = "\n".join(s.text for s in sec_list)
        merged_pages = tuple(sorted({p for s in sec_list for p in s.pages}))
        complexity = _estimate_complexity(primary.title, merged_text)
        est_minutes = max(15, min(180, round(len(merged_text.split()) / 12) + 20))
        importance, exam_ev = _compute_material_exam_evidence(
            title=primary.title,
            text=merged_text,
            pages=merged_pages,
            total_pages=total_pages,
            is_dedicated_heading=primary.is_dedicated_heading,
        )
        confidence = 0.85 if primary.is_dedicated_heading else 0.55
        status = "auto_confirmed" if confidence >= 0.7 else "needs_review"
        prereqs: tuple[str, ...] = ()
        if primary.parent_title:
            prereqs = (primary.parent_title,)
        elif previous_root_title and complexity == "high":
            prereqs = (previous_root_title,)
        if primary.parent_title is None:
            previous_root_title = primary.title

        snippet = re.sub(r"\s+", " ", merged_text).strip()[:280]
        desc = (
            f"Extracted from {material_title} (pp. {merged_pages[0]}–{merged_pages[-1]}): "
            f"{snippet[:160]}"
        )
        results.append(
            ClassifiedTopic(
                title=primary.title,
                description=desc,
                parent_title=primary.parent_title,
                complexity=complexity,
                importance_score=importance,
                estimated_minutes=est_minutes,
                confidence=confidence,
                classification_status=status,
                key_concepts=_extract_key_concepts(merged_text, primary.title),
                pages=merged_pages,
                snippet=snippet,
                prerequisite_titles=prereqs,
                material_exam_evidence=exam_ev,
            )
        )
    return results


def classify_document_topics(
    pages: list[CleanedPage],
    *,
    course_title: str,
    material_title: str,
    llm_provider: LLMProvider | None = None,
    llm_provider_name: str = "fake",
) -> list[ClassifiedTopic]:
    """Extract document structure and classify coherent topics/subtopics."""
    sections = extract_document_structure(pages)
    if llm_provider is None or llm_provider_name == "fake":
        return _deterministic_classify(pages, sections, material_title=material_title)

    total_pages = max(1, len(pages))
    summary_lines: list[str] = []
    if sections:
        for idx, sec in enumerate(sections[:20], start=1):
            p_str = ",".join(str(p) for p in sec.pages[:8])
            excerpt = re.sub(r"\s+", " ", sec.text)[:350]
            summary_lines.append(
                f"[{idx}] Heading: {sec.title} (Pages: {p_str})\nExcerpt: {excerpt}"
            )
    else:
        for p in pages[:10]:
            excerpt = re.sub(r"\s+", " ", p.text)[:350]
            summary_lines.append(f"[Page {p.page_no}] {excerpt}")

    _, sys_msg, user_msg = render_prompt(
        "topic_classify_v1",
        course_title=course_title,
        material_title=material_title,
        sections_summary="\n\n".join(summary_lines),
    )
    try:
        validated = parse_and_validate(
            llm_provider,
            system=sys_msg,
            messages=[ChatMessage(role="user", content=user_msg)],
            model_cls=_LLMTopicPayload,
            json_schema=_LLMTopicPayload.model_json_schema(),
            temperature=0.1,
            max_output_tokens=1400,
            max_repairs=1,
        )
        parsed = validated.data
        page_lookup = {p.page_no: p.text for p in pages}
        out: list[ClassifiedTopic] = []
        for item in parsed.topics:
            if normalize_topic_key(item.title) in {"general", "miscellaneous", "notes", "document"}:
                continue
            valid_pages = tuple(sorted({p for p in item.pages if 1 <= p <= total_pages})) or (1,)
            combined_text = "\n".join(page_lookup.get(p, "") for p in valid_pages)
            importance, exam_ev = _compute_material_exam_evidence(
                title=item.title,
                text=combined_text,
                pages=valid_pages,
                total_pages=total_pages,
                is_dedicated_heading=True,
            )
            raw_comp = item.complexity.lower()
            comp = raw_comp if raw_comp in {"low", "medium", "high"} else "medium"
            conf = max(0.0, min(1.0, float(item.confidence)))
            out.append(
                ClassifiedTopic(
                    title=item.title.strip()[:120],
                    description=item.description.strip()[:600],
                    parent_title=item.parent_title.strip()[:120] if item.parent_title else None,
                    complexity=comp,
                    importance_score=importance,
                    estimated_minutes=max(15, min(300, item.estimated_minutes)),
                    confidence=conf,
                    classification_status="auto_confirmed" if conf >= 0.7 else "needs_review",
                    key_concepts=tuple(k.strip() for k in item.key_concepts if k.strip())[:6],
                    pages=valid_pages,
                    snippet=re.sub(r"\s+", " ", combined_text).strip()[:280],
                    prerequisite_titles=tuple(
                        p.strip() for p in item.prerequisite_titles if p.strip()
                    ),
                    material_exam_evidence=exam_ev,
                )
            )
        if out:
            return out
    except (LLMError, ValueError):
        pass

    return _deterministic_classify(pages, sections, material_title=material_title)
