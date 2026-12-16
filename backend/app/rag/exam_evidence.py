"""Channel B: External exam-relevance evidence collector (Stage 2)."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from urllib.parse import quote_plus, unquote

import httpx

_DDG_HTML_URL = "https://html.duckduckgo.com/html/?q={query}"
_LINK_RE = re.compile(
    r'<a[^>]+class="result__a"[^>]+href="(?P<href>[^"]+)"[^>]*>(?P<title>.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
_SNIPPET_RE = re.compile(
    r'<a[^>]+class="result__snippet"[^>]*>(?P<snippet>.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(raw: str) -> str:
    return re.sub(r"\s+", " ", _TAG_RE.sub("", raw)).strip()


def _extract_target_url(href: str) -> str:
    if "uddg=" in href:
        part = href.split("uddg=", 1)[1].split("&", 1)[0]
        return unquote(part)
    return href


def fetch_external_exam_evidence(
    *,
    course_title: str,
    topic_title: str,
    timeout_seconds: float = 6.0,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, object]:
    """Search public web results for exam/syllabus evidence for a topic.

    Never sends private user notes. Explicitly marks `status='unavailable'` if offline
    or if no credible results are found.
    """
    retrieved_at = datetime.now(UTC).isoformat()
    safe_query = f"{course_title} {topic_title} exam questions syllabus".strip()
    url = _DDG_HTML_URL.format(query=quote_plus(safe_query))

    try:
        with httpx.Client(
            timeout=timeout_seconds,
            follow_redirects=True,
            transport=transport,
            headers={"User-Agent": "IntelliLearn-StudyAssistant/1.0"},
        ) as client:
            resp = client.get(url)
            if resp.status_code != 200:
                return {
                    "status": "unavailable",
                    "retrieved_at": retrieved_at,
                    "query": safe_query,
                    "sources": [],
                    "note": f"External search returned HTTP {resp.status_code}.",
                }
            html = resp.text
    except httpx.HTTPError:
        return {
            "status": "unavailable",
            "retrieved_at": retrieved_at,
            "query": safe_query,
            "sources": [],
            "note": "External exam evidence unavailable (network offline or request timed out).",
        }

    links = _LINK_RE.findall(html)
    snippets = _SNIPPET_RE.findall(html)
    sources: list[dict[str, object]] = []
    for idx, (href, raw_title) in enumerate(links[:5]):
        target_url = _extract_target_url(href)
        if not target_url.startswith(("http://", "https://")):
            continue
        title = _strip_html(raw_title)[:180]
        snippet = _strip_html(snippets[idx])[:260] if idx < len(snippets) else ""
        if not title:
            continue
        sources.append(
            {
                "title": title,
                "url": target_url,
                "retrieved_at": retrieved_at,
                "topic_mapping": topic_title,
                "confidence": 0.65 if topic_title.lower() in f"{title} {snippet}".lower() else 0.4,
                "snippet": snippet,
            }
        )

    if not sources:
        return {
            "status": "unavailable",
            "retrieved_at": retrieved_at,
            "query": safe_query,
            "sources": [],
            "note": "No credible external exam or syllabus references found.",
        }

    return {
        "status": "available",
        "retrieved_at": retrieved_at,
        "query": safe_query,
        "sources": sources,
        "note": f"Found {len(sources)} external reference(s) for '{topic_title}'.",
    }
