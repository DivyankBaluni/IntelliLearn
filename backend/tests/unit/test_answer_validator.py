"""Unit tests for T-206: answer_validator (docs/05 §4.1)."""

import pytest

from app.ai.validators.answer_validator import (
    QAOutput,
    has_markdown_table,
    is_comparison_question,
    validate_comparison_table,
    validate_qa_output,
)


def test_answer_validator_removes_unknown_labels_and_downgrades_empty_sources() -> None:
    raw = QAOutput(
        answer="Deadlock occurs when [S1] and [S99] hold.",
        grounded=True,
        used_sources=["S1", "S99", "S1"],
    )
    cleaned = validate_qa_output(raw, valid_labels={"S1", "S2"})
    assert cleaned.used_sources == ["S1"]
    assert "[S99]" not in cleaned.answer
    assert "[S1]" in cleaned.answer
    assert cleaned.grounded is True

    # If all cited labels were unknown -> downgraded to grounded=False
    ungrounded_raw = QAOutput(
        answer="Something [S99].",
        grounded=True,
        used_sources=["S99"],
    )
    downgraded = validate_qa_output(ungrounded_raw, valid_labels={"S1"})
    assert downgraded.used_sources == []
    assert downgraded.grounded is False
    assert "[S99]" not in downgraded.answer
    assert "No verified course source" in downgraded.answer


def test_answer_validator_truncates_over_4000_chars() -> None:
    raw = QAOutput(
        answer="A" * 5000,
        grounded=True,
        used_sources=["S1"],
    )
    cleaned = validate_qa_output(raw, valid_labels={"S1"})
    assert len(cleaned.answer) <= 4000
    assert cleaned.answer.endswith("... [truncated]")


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Differentiate process and thread.", True),
        ("Compare FCFS and SJF scheduling.", True),
        ("Differentiate paging and segmentation.", True),
        ("Process vs thread", True),
        ("Explain deadlock.", False),
        ("Explain semaphores with an example.", False),
    ],
)
def test_is_comparison_question_detection(query: str, expected: bool) -> None:
    assert is_comparison_question(query) is expected


def test_validate_comparison_table_enforces_table_when_grounded() -> None:
    table_md = (
        "| Aspect | Process | Thread |\n"
        "| --- | --- | --- |\n"
        "| Memory | Separate address space [S1] | Shared address space [S1] |\n"
        "| Overhead | High context-switch cost | Low context-switch cost |"
    )
    assert has_markdown_table(table_md) is True
    ok = QAOutput(answer=table_md, grounded=True, used_sources=["S1"])
    assert validate_comparison_table(ok, require_if_grounded=True) == ok

    prose = QAOutput(
        answer="Processes have separate memory while threads share memory [S1].",
        grounded=True,
        used_sources=["S1"],
    )
    with pytest.raises(ValueError, match="Markdown comparison table"):
        validate_comparison_table(prose, require_if_grounded=True)

    # Not-covered comparison (grounded=False) is allowed without a table
    not_cov = QAOutput(answer="Not covered in materials.", grounded=False, used_sources=[])
    assert validate_comparison_table(not_cov, require_if_grounded=True) == not_cov
