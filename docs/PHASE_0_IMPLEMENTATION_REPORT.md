# IntelliLearn — Phase 0 Implementation Report

**Date:** 2026-12-07  
**Worktree:** `intellilearn_functional_debugging_ui` (base commit `922aa5a`)  
**API & Schema Compliance:** Preserved the 55-route OpenAPI contract, `StudyPlanCreate` schema, and 21-table PostgreSQL schema with zero migrations.

---

## Summary of Changes by Batch

### Batch 1 — Shell, Navigation & Sidebar (`PASS`)
- **`frontend/css/base.css`:**
  - Added `.status-banner[hidden] { display: none; }` so the empty hidden `#global-status-banner` no longer renders a ~17px amber/brown bar below `<header class="topbar">`.
  - Increased desktop specificity to `.topbar .topbar__menu-btn { display: none; }` at `@media (min-width: 1024px)` so `components.css` `.icon-btn` no longer overrides it and exposes a broken desktop hamburger button.
  - Updated `.shell.is-sidebar-collapsed` rules to keep `.sidebar__brand` (`productMark(20)`) visible while hiding `.sidebar__wordmark`.
- **`frontend/js/shell.js`:**
  - Added `Escape` key handler calling `closeDrawer({ restoreFocus: true })` to return keyboard focus to `#topbar-menu-btn`.
  - Added `matchMedia("(min-width: 1024px)")` viewport change listener to close any open mobile drawer and clear `#shell-backdrop` when resizing to desktop.
  - Added `title="IntelliLearn"` and `aria-label="IntelliLearn home"` on `.sidebar__brand`.

### Batch 2 — Study Partner & Bounded Composer (`PASS`)
- **`frontend/css/pages.css` & `frontend/js/pages/study-partner.js`:**
  - Redesigned `.sp-layout` into a viewport-bounded chat workspace with a compact `.sp-sidebar` conversation rail (subtle icon actions for Rename/Delete, clear `.is-active` highlight), scrollable `.sp-messages` thread, and bottom-anchored `.sp-composer`.
  - Added `syncComposerHeight(textarea)` (`min-height: 44px`, `max-height: 180px`, `resize: none`, `overflow-y: auto` above 180px).
  - Preserved `isTouchPrimaryDevice`, `handleComposerKeydown`, `renderMarkdownLite(msg.content)`, conversation CRUD, and `[S#]` citation panels.

### Batch 3 — Quiz Grounding & Explanation Handoff (`PASS`)
- **`backend/app/ai/prompts/quiz_generate_v1.md`:** Added strict `<context>`-only grounding rules forbidding outside knowledge and instructing the model to output fewer questions rather than fabricating unsupported ones.
- **`backend/app/ai/workflows/quiz_generation.py`:** Added pre-LLM material sufficiency check (`total_words < max(15, requested_count * 8)`) and `_is_grounded_in_chunks` content-token overlap verification for non-fake LLM providers.
- **`backend/tests/unit/test_quiz_generation.py`:** Added `test_quiz_generation_rejects_ungrounded_and_insufficient_material_for_real_provider`.
- **`frontend/js/pages/quizzes.js` & `frontend/js/pages/study-partner.js`:**
  - Added `#qz-material` scope selector using existing `QuizCreate.material_ids` and disabled topics with 0 ready materials in `#qz-topic`.
  - Fixed per-question `time_taken_seconds` tracking in `renderAttemptView`.
  - Hydrated real source excerpts (`loadChunkLookup` via existing `GET /materials/{id}/chunks`) into `Source evidence` blocks in `renderResultView` without fabricating metadata.
  - Implemented `"Explain in Study Partner"` handoff via `sessionStorage` (`intellilearn.sp_handoff`), pre-selecting `Explain simply`, topic scope, and pre-filling `#sp-question` with question, options, selected/correct answers, and source references.

### Batch 4 — Planner, Recommendations, Analytics & Dashboards (`PASS`)
- **`frontend/js/pages/plan.js`:** Added `Mon`–`Sun` weekday checkboxes (`study_weekdays`), `Today` / `This Week` / `All Tasks` views, date-grouped timetable, `Overdue` / `Pending` / `Completed` badges, topic-level progress breakdown, and an `Edit & reschedule task` modal using `PATCH /study-tasks/{task_id}`.
- **`backend/app/modules/recommendations/service.py`:** Enriched `refresh_recommendations` with persisted recent incorrect answer counts (`AttemptAnswer`) and active pending study task counts (`StudyTask`) in `score_components`, `reason_codes`, and `explanation`.
- **`frontend/js/pages/recommendations.js`:** Rendered `reason_codes` badges, `Evidence: ...` score components, and direct actions (`Practice Quiz` / `Review Material`, `Ask Study Partner`, `Add to Study Plan`, `Complete`, `Dismiss`).
- **`frontend/js/pages/analytics.js`:** Added axis labels/units, legend explanations, `"How metrics are calculated"` disclosure, and interactive hover/focus/click `.chart-tooltip` overlays on both SVG charts.
- **`frontend/js/pages/courses.js` & `frontend/js/pages/course-overview.js`:** Added real-data summary cards, `Upcoming Study Tasks`, `Recommended Next Actions`, section shortcuts, `Topics Needing Attention`, `Recent Quizzes`, and `Edit` / `Prerequisites` topic modals (`PATCH /topics/{id}`, `PUT /topics/{id}/prerequisites`).
- **CSP compliance:** Replaced inline `style` attributes with `.mt-2` and `.mb-5` utility classes in `frontend/css/pages.css` after live browser verification flagged `style-src 'self'` CSP violations.

### Batch 5 — Ingestion Test Fix, Playwright E2E & Quality Gate (`PASS`)
- **`backend/tests/integration/test_ingestion_workflow.py`:** Fixed pre-existing `test_ingestion_failure_modes_clean_up_chunks_and_vectors` race by monkeypatching `app.modules.materials.service.run_material_ingestion` so Starlette `TestClient` `BackgroundTasks` does not mark `m2` `ready` before `_FailingEmbedder` runs.
- **`frontend/package.json`, `frontend/playwright.config.mjs`, `frontend/tests/e2e/phase0_regression.spec.mjs`:** Added dev-only `@playwright/test` E2E suite covering all 15 user-journey, responsive, theme, persistence, console-error, and network checks.

---

## Audit Item Final Status Matrix

| Audit ID | Issue | Status | Notes |
|---|---|---|---|
| `P0-1` | Empty brown `.status-banner` bar | **PASS** | Fixed via `.status-banner[hidden]`; verified in browser & Playwright |
| `P0-2` | Desktop hamburger scrim & Escape/resize | **PASS** | Fixed CSS specificity + `Escape`/resize handlers; verified in browser & Playwright |
| `P0-3` | Unbounded Study Partner composer | **PASS** | Fixed `44px–180px` bounds, `resize: none`, internal scroll; verified |
| `P0-4` | Quiz grounding & explanation flow | **PASS** | Prompt + workflow sufficiency/grounding + `Source evidence` + Study Partner handoff verified |
| `P0-5` | Pre-existing ingestion test race | **PASS** | Fixed test-harness `BackgroundTasks` interference; `108 passed, 1 skipped` |
| `P1-1` | Collapsed sidebar hides branding | **PASS** | Retains `productMark(20)` + `title="IntelliLearn"` |
| `P1-2` | Study Partner & Conversations layout | **PASS** | Compact rail + bounded scrollable chat + preserved CRUD |
| `P1-3` | Study Planner redesign | **PASS** | Weekday availability, Today/Week/All views, overdue, edit/reschedule, persistence |
| `P1-4` | Recommendations evidence & actions | **PASS** | `reason_codes`, `score_components`, mistake/plan signals, Study Partner & Plan actions |
| `P1-5` | Analytics tooltips & definitions | **PASS** | Mouse/keyboard/touch tooltips, axis labels/units, metric definitions |
| `P1-6` | Dashboard & Subject Overview | **PASS** | Real-data summaries, shortcuts, topic edit & prerequisites modals |
| `P2-1` | Playwright E2E regression suite | **PASS** | `phase0_regression.spec.mjs` passes across 3 viewports & 2 themes |
| `P2-2` | Icon/CSP/component consistency | **PASS** | Zero CSP violations, zero horizontal overflow |
| — | Quiz question-reporting endpoint | **DEFERRED** | Excluded by constraint to preserve 55-route OpenAPI contract |
| — | `StudyPlanCreate` `topic_ids`/`exam_date` | **DEFERRED** | Excluded by constraint to preserve existing API contract |
