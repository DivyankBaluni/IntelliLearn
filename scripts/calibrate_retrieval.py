"""Calibrate RETRIEVAL_MIN_SCORE against a labelled gold QA JSONL set (docs/05 §5.5)."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[1]
_BACKEND_DIR = _REPO_ROOT / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.core.db import get_session_factory  # noqa: E402
from app.rag.retriever import CourseRetriever  # noqa: E402
from app.rag.runtime import get_embedder, get_vector_store  # noqa: E402


def _summarize_scores(scores: list[float]) -> dict[str, float] | None:
    if not scores:
        return None
    ordered = sorted(scores)
    return {
        "count": float(len(ordered)),
        "min": round(ordered[0], 4),
        "mean": round(statistics.mean(ordered), 4),
        "median": round(statistics.median(ordered), 4),
        "max": round(ordered[-1], 4),
    }


def evaluate_gold_set(
    retriever: CourseRetriever,
    db: Any,
    *,
    course_id: uuid.UUID,
    gold_path: Path,
) -> dict[str, Any]:
    """Run retrieval over a JSONL gold set and compute Recall@k, MRR, and score stats."""
    records = [
        json.loads(line)
        for line in gold_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    answerable_scores: list[float] = []
    unanswerable_scores: list[float] = []
    hits_at_1 = 0
    hits_at_3 = 0
    hits_at_6 = 0
    mrr_sum = 0.0
    answerable_total = 0

    for item in records:
        question = str(item["question"])
        answerable = bool(item.get("answerable", True))
        expected_pages = set(int(p) for p in item.get("expected_pages", []))
        expected_material = item.get("expected_material")

        # Evaluate with min_score=0.0 so we observe full score distributions
        result = retriever.retrieve(
            db,
            course_id=course_id,
            query=question,
            min_score=0.0,
            top_k=6,
        )
        top_score = result.max_score
        if not answerable:
            unanswerable_scores.append(top_score)
            continue

        answerable_total += 1
        answerable_scores.append(top_score)

        first_match_rank: int | None = None
        for idx, ch in enumerate(result.chunks, start=1):
            page_match = (
                not expected_pages
                or any(p in range(ch.page_start, ch.page_end + 1) for p in expected_pages)
            )
            mat_match = (
                not expected_material
                or str(expected_material).lower() in ch.material_title.lower()
            )
            if page_match and mat_match:
                first_match_rank = idx
                break

        if first_match_rank is not None:
            mrr_sum += 1.0 / first_match_rank
            if first_match_rank <= 1:
                hits_at_1 += 1
            if first_match_rank <= 3:
                hits_at_3 += 1
            if first_match_rank <= 6:
                hits_at_6 += 1

    suggested_threshold: float | None = None
    if answerable_scores and unanswerable_scores:
        suggested_threshold = round(
            (max(unanswerable_scores) + min(answerable_scores)) / 2.0,
            4,
        )

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "course_id": str(course_id),
        "gold_file": str(gold_path),
        "total_questions": len(records),
        "answerable_questions": answerable_total,
        "unanswerable_questions": len(unanswerable_scores),
        "recall_at_1": round(hits_at_1 / answerable_total, 4) if answerable_total else None,
        "recall_at_3": round(hits_at_3 / answerable_total, 4) if answerable_total else None,
        "recall_at_6": round(hits_at_6 / answerable_total, 4) if answerable_total else None,
        "mrr": round(mrr_sum / answerable_total, 4) if answerable_total else None,
        "answerable_score_distribution": _summarize_scores(answerable_scores),
        "unanswerable_score_distribution": _summarize_scores(unanswerable_scores),
        "suggested_min_score_provisional": suggested_threshold,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Calibrate retrieval threshold using gold QA set.")
    parser.add_argument("--course", type=uuid.UUID, required=True, help="Target course UUID.")
    parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Path to gold_qa.jsonl (defaults to data/eval/gold_qa.jsonl).",
    )
    parser.add_argument("--output", type=Path, default=None, help="Output report JSON path.")
    args = parser.parse_args(argv)

    settings = get_settings()
    settings.ensure_data_dirs()
    gold_path = args.input or (settings.resolved_data_dir / "eval" / "gold_qa.jsonl")
    if not gold_path.is_file():
        print(
            f"Gold QA file not found at {gold_path}. "
            "Create it using backend/tests/fixtures/gold_qa_example.jsonl as a template.",
            file=sys.stderr,
        )
        return 1

    retriever = CourseRetriever(
        embedder=get_embedder(settings),
        vector_store=get_vector_store(settings),
        settings=settings,
    )
    with get_session_factory()() as db:
        report = evaluate_gold_set(retriever, db, course_id=args.course, gold_path=gold_path)

    date_tag = datetime.now(UTC).strftime("%Y%m%d")
    out_path = args.output or (
        settings.resolved_data_dir / "reports" / f"retrieval_{date_tag}.json"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Retrieval calibration report written to {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
