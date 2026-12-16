# Phase 5 — Recommendations Report

**Date:** 2026-12-07 | **Gate:** **PASS**

- **Backend (`backend/app/modules/recommendations/service.py`):** Enriched `refresh_recommendations` with persisted recent incorrect answer counts (`AttemptAnswer`) and active pending `StudyTask` counts per topic in `score_components`, `reason_codes` (`recurring_mistakes`), and `explanation`.
- **Frontend (`frontend/js/pages/recommendations.js`):** Rendered `reason_codes` badges, `Evidence: ...` score components, `"Practice Quiz"` / `"Review Material"`, `"Learn prerequisite: <topic>"` (when `prerequisite_gap` is present), `"Ask Study Partner"`, `"Add to Study Plan"`, `"Complete"`, and `"Dismiss"`. Explicitly discloses that rankings use deterministic rules + `baseline_beta_decay_v1` rather than a trained ML model.
- **Verification:** `test_recommendations_and_planner.py` + `04_planner_recommendations_analytics.spec.mjs` passed.
