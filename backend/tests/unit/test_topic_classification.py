"""Stage 2 unit tests: topic classification, duplicate detection, and exam evidence."""

from __future__ import annotations

import httpx

from app.rag.cleaning import CleanedPage
from app.rag.exam_evidence import fetch_external_exam_evidence
from app.rag.topic_classifier import (
    classify_document_topics,
    normalize_topic_key,
    topic_similarity,
)


def test_structured_pages_classify_meaningful_topics_and_subtopics() -> None:
    pages = [
        CleanedPage(
            page_no=1,
            word_count=45,
            is_empty=False,
            text=(
                "1. Process Management\n"
                "An operating system manages processes, process states, and PCB structures.\n"
                "Definition: A process is a program in execution.\n"
                "1.1 CPU Scheduling\n"
                "CPU scheduling algorithms such as FCFS and SJF allocate CPU time.\n"
                "Example: Compute average waiting time for FCFS scheduling.\n"
            ),
        ),
        CleanedPage(
            page_no=2,
            word_count=35,
            is_empty=False,
            text=(
                "2. Deadlocks\n"
                "Deadlock occurs when processes wait indefinitely for resources.\n"
                "Theorem: Four necessary conditions for deadlock are mutual exclusion, "
                "hold and wait, no preemption, and circular wait.\n"
            ),
        ),
    ]
    topics = classify_document_topics(
        pages,
        course_title="Operating Systems",
        material_title="OS Lecture Notes",
    )
    titles = [t.title for t in topics]
    assert "General" not in titles
    assert any("Process Management" in t for t in titles)
    assert any("CPU Scheduling" in t for t in titles)
    assert any("Deadlocks" in t for t in titles)

    cpu = next(t for t in topics if "CPU Scheduling" in t.title)
    assert cpu.parent_title is not None
    assert "Process Management" in cpu.parent_title
    assert cpu.pages == (1,)
    assert cpu.material_exam_evidence["dedicated_section"] is True
    assert cpu.material_exam_evidence["has_definitions_or_formulas"] is True


def test_unstructured_text_never_defaults_to_general() -> None:
    pages = [
        CleanedPage(
            page_no=1,
            word_count=24,
            is_empty=False,
            text=(
                "Virtual memory allows execution of processes that are not completely in memory. "
                "Demand paging loads pages only when referenced by the running program."
            ),
        )
    ]
    topics = classify_document_topics(
        pages,
        course_title="Operating Systems",
        material_title="Raw Notes",
    )
    assert len(topics) == 1
    assert topics[0].title.lower() != "general"
    assert topics[0].classification_status == "needs_review"


def test_duplicate_topic_normalization_and_similarity() -> None:
    assert normalize_topic_key("1.2 CPU Scheduling") == normalize_topic_key("cpu scheduling")
    assert topic_similarity("Process Synchronization", "process synchronizations") >= 0.75
    assert topic_similarity("Deadlocks", "Virtual Memory") < 0.3


def test_external_exam_evidence_available_and_offline_unavailable() -> None:
    html = (
        "<html><body>"
        '<a class="result__a" href="https://example.edu/os-past-papers">'
        "CS301 Deadlocks Past Exam Questions</a>"
        '<a class="result__snippet">'
        "Frequently tested: deadlock conditions and Banker algorithm.</a>"
        "</body></html>"
    )
    ok_transport = httpx.MockTransport(lambda req: httpx.Response(200, text=html))
    res_ok = fetch_external_exam_evidence(
        course_title="Operating Systems",
        topic_title="Deadlocks",
        transport=ok_transport,
    )
    assert res_ok["status"] == "available"
    assert len(res_ok["sources"]) == 1  # type: ignore[arg-type]

    def _fail(_req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    res_err = fetch_external_exam_evidence(
        course_title="Operating Systems",
        topic_title="Deadlocks",
        transport=httpx.MockTransport(_fail),
    )
    assert res_err["status"] == "unavailable"
    assert res_err["sources"] == []


def test_single_word_and_mixed_title_headings_and_sparse_fallback() -> None:
    pages = [
        CleanedPage(
            page_no=1,
            word_count=30,
            is_empty=False,
            text=(
                "Introduction to Operating Systems\n"
                "An operating system manages hardware resources for user programs.\n"
                "Deadlocks\n"
                "Deadlock happens when processes block each other in a cycle.\n"
                "Unit II: Memory Management\n"
                "Paging divides physical RAM into frames and logical pages.\n"
            ),
        )
    ]
    topics = classify_document_topics(
        pages,
        course_title="Operating Systems",
        material_title="Syllabus Notes",
    )
    titles = [t.title for t in topics]
    assert "Introduction to Operating Systems" in titles
    assert "Deadlocks" in titles
    assert "Memory Management" in titles

    # Sparse unclassifiable boilerplate returns [] instead of 'General'
    sparse = [
        CleanedPage(
            page_no=1,
            word_count=6,
            is_empty=False,
            text="see the notes on this page",
        )
    ]
    assert (
        classify_document_topics(
            sparse,
            course_title="Operating Systems",
            material_title="Blankish",
        )
        == []
    )
