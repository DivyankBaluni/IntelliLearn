# IntelliLearn — Phase 0A Functional & UI/UX Audit

**Date:** 2026-12-07  
**Worktree:** `intellilearn_functional_debugging_ui` (commit `922aa5a`)  
**Live Verification Target:** `http://127.0.0.1:8001/` (`SERVE_FRONTEND=true`, isolated worktree `.env` & `./data`, `API_PORT=8001`)  
**Baseline Tests:**
- **Frontend (`node --test`):** 11 passed, 0 failed, 0 skipped.
- **Backend (`pytest`):** 106 passed, 1 failed (`test_ingestion_failure_modes_clean_up_chunks_and_vectors`, pre-existing `TestClient`/`BackgroundTasks` race), 1 skipped (`@pytest.mark.live`).

---

## 1. Architecture, Routing & State Overview

- **Backend:** Modular monolith (`backend/app/`) using FastAPI, SQLAlchemy 2, Alembic (`0001_initial`, 21 tables + `alembic_version`), PostgreSQL 15+, PyMuPDF, `sentence-transformers` (`all-MiniLM-L6-v2`), `faiss-cpu`, and Groq (`openai/gpt-oss-120b` primary) behind `app/ai/llm/`.
- **Frontend:** Vanilla HTML5, CSS3 (`tokens.css` → `base.css` → `components.css` → `pages.css`), and ES modules (`frontend/js/`):
  - `router.js`: Hash-based router (`#/courses`, `#/courses/:id`, `#/courses/:id/materials`, `#/courses/:id/study-partner`, `#/courses/:id/quizzes`, `#/courses/:id/analytics`, `#/courses/:id/recommendations`, `#/courses/:id/plan`).
  - `state.js`: In-memory state (`user`, `courses`, `currentCourse`, `sidebarSubjects`, `health`, `activeRoute`).
  - `api.js`: Fetch wrapper injecting `X-IntelliLearn-Client: web` on mutating requests and mapping backend `error.code` values to user messages.
  - `sanitize.js`: Safe DOM builder (`el`, `clearEl`) and markdown renderer (`renderMarkdownLite`) with zero `.innerHTML` usage.
- **Browser Automation:** No `package.json` or Playwright configuration exists yet in the repository.

---

## 2. Section-by-Section Functional Audit

| # | Section | Frontend Entry | Backend Endpoints | Empty / Loading / Error / Populated States | Key Gaps |
|---|---|---|---|---|---|
| 1 | **Dashboard / Overview** | `frontend/js/pages/courses.js` | `GET /courses`, `POST /courses`, `PATCH /courses/{id}`, `DELETE /courses/{id}` | Loading, empty, search-empty, error, and populated card grid exist | Shows only subject cards + counts; no cross-subject summary (today's tasks, recent activity, recent quizzes, recommended next actions) |
| 2 | **Subject Overview** | `frontend/js/pages/course-overview.js` | `GET /courses/{id}`, `GET /courses/{id}/progress`, `GET /courses/{id}/topics?tree=true` | Loading, error, populated stats + topic tree | Shows only 4 stat cards + topic list; no recent quiz performance, pending study tasks, weak topics, or section shortcuts |
| 3 | **Topics & Prerequisites** | `frontend/js/pages/course-overview.js` | `POST /courses/{id}/topics`, `PATCH /topics/{id}`, `DELETE /topics/{id}`, `GET/PUT /topics/{id}/prerequisites` | Topic creation/deletion works; default topic protected | Prerequisite editing (`PUT /topics/{id}/prerequisites`) and topic editing (`PATCH /topics/{id}`) are **missing from the UI** even though backend endpoints exist |
| 4 | **Materials & PDF Ingestion** | `frontend/js/pages/materials.js` | `GET/POST /courses/{id}/materials`, `GET/PATCH/DELETE /materials/{id}`, `POST /materials/{id}/reprocess`, `GET /materials/{id}/chunks`, `GET /materials/{id}/file` | Loading, empty, error, upload validation, status polling | Functional; `test_ingestion_failure_modes_clean_up_chunks_and_vectors` has a pre-existing `TestClient` `BackgroundTasks` race |
| 5 | **Study Partner** | `frontend/js/pages/study-partner.js` | `POST /conversations/{id}/messages` | Loading, no-ready-materials empty state, error toast | Layout & composer usability issues (unbounded textarea, tall card composer, awkward conversation cards) |
| 6 | **Conversations & History** | `frontend/js/pages/study-partner.js` | `GET/POST /courses/{id}/conversations`, `GET/PATCH/DELETE /conversations/{id}` | Empty, active, rename/delete modals | Conversation cards dominate left rail with inline Rename/Delete buttons; mobile uses modal |
| 7 | **Quiz Generation & Attempts** | `frontend/js/pages/quizzes.js` | `GET/POST /courses/{id}/quizzes`, `GET/DELETE /quizzes/{id}`, `POST /quizzes/{id}/attempts`, `GET /attempts/{id}`, `POST /attempts/{id}/submit` | Loading, no-material guard, polling, attempt form, result view | Prompt lacks strict context-only constraint; results hide supporting source excerpts; no "Explain in Study Partner" or "Report question" flow |
| 8 | **Analytics** | `frontend/js/pages/analytics.js` | `GET /courses/{id}/analytics/{overview,topics,history,activity}`, `POST /analytics/recompute` | Loading, empty states, error, populated | Static SVGs without hover/focus tooltips, missing axis labels/units, no metric formula explanation |
| 9 | **Recommendations** | `frontend/js/pages/recommendations.js` | `GET /courses/{id}/recommendations`, `POST /recommendations/refresh`, `PATCH /recommendations/{id}` | Loading, empty, error, populated | Ignores `reason_codes` & `score_components`; lacks Study Partner / Add-to-Plan actions; backend ranking doesn't use quiz mistake/study-plan signals |
| 10 | **Study Planner** | `frontend/js/pages/plan.js` | `GET/POST /courses/{id}/study-plans`, `GET/PATCH/DELETE /study-plans/{id}`, `POST /study-plans/{id}/adjust`, `POST /study-plans/{id}/tasks`, `PATCH/DELETE /study-tasks/{id}` | Loading, create form, active plan | Hardcodes `study_weekdays: [0..6]`; no topic selection/prioritization, daily/weekly timetable views, overdue badges, or task editing/rescheduling UI |
| 11 | **Navigation, Themes & Responsive** | `frontend/index.html`, `shell.js`, `css/*` | `GET /health`, `GET /users/me` | Paper Light & Graphite Dark themes | Empty brown `.status-banner` bar, broken desktop hamburger button, missing Escape-to-close, collapsed sidebar hides brand mark |

---

## 3. Prioritized Findings

### P0 — Critical

#### P0-1: Empty Brown/Gold Horizontal Bar Below Header (`.status-banner`)
- **Affected components:** `frontend/index.html:24`, `frontend/css/base.css:322-332`
- **Reproduction:** Load `/` or any route when `health.status === "ok"`. Inspect `#global-status-banner` directly beneath `<header class="topbar">`.
- **Evidence:** Live browser inspection confirmed `div.status-banner` renders at `top: 56.8px`, `height: 16.8px` with `innerHTML: ""`, `padding: 8px 16px`, and `backgroundColor: rgba(226, 176, 78, 0.16)` (dark) / `rgba(138, 75, 8, 0.12)` (light) on both desktop and mobile.
- **Root cause:** `#global-status-banner` uses the HTML `hidden` attribute, but `.status-banner` in `base.css:323` sets `display: flex` without a `.status-banner[hidden] { display: none; }` rule. Author `display: flex` overrides the browser's default `[hidden]` display rule.
- **Proposed fix (Frontend-only):** Add `.status-banner[hidden] { display: none; }` in `frontend/css/base.css`.

#### P0-2: Hamburger Menu Darkens Screen on Desktop & Lacks Escape/Resize Handling
- **Affected components:** `frontend/index.html:11-12`, `frontend/css/base.css:352-354`, `frontend/css/components.css:1-17`, `frontend/js/shell.js:61-79`
- **Reproduction:** On desktop (`>= 1024px`), click the topbar three-line menu button (`#topbar-menu-btn`). The screen darkens with `.shell-backdrop` (`z-index: 850`) while the sidebar is already visible. On mobile (`390×844`), open the drawer and press `Escape`—the drawer stays open.
- **Root cause:** In `index.html`, `components.css` is loaded after `base.css`. Both `.icon-btn` (`components.css:2`) and `.topbar__menu-btn` (`base.css:352`) have specificity `(0,1,0)`, so `.icon-btn { display: inline-flex }` overrides `.topbar__menu-btn { display: none }` at `min-width: 1024px`. Additionally, `shell.js` binds backdrop click to `closeDrawer()` (and `router.js:41` already calls `closeDrawer()` on `hashchange`), but `shell.js` has no `Escape` key handler (returning focus to `#topbar-menu-btn`) or resize-to-desktop (`>= 1024px`) cleanup.
- **Proposed fix (Frontend-only):** Use `.topbar .topbar__menu-btn { display: none; }` at `min-width: 1024px`, add `Escape` key closing (returning focus to `#topbar-menu-btn`), and close the drawer on resize above `1024px`.

#### P0-3: Study Partner Composer Sizing & Unbounded Resize
- **Affected components:** `frontend/js/pages/study-partner.js:427-508`, `frontend/css/pages.css:148-258`
- **Reproduction:** Open Study Partner. The composer is a large multi-row `.card` at the bottom of normal document flow, and `#sp-question` is a plain `<textarea rows="3">` with no `min-height`, `max-height`, or `resize: none`, allowing manual dragging to a few pixels tall or nearly full-screen height.
- **Root cause:** No bounded auto-grow sizing logic (`min-height` / `max-height` + internal `overflow-y: auto` + `resize: none`) or bottom-anchored chat workspace layout exists.
- **Proposed fix (Frontend-only):** Constrain composer width, set `resize: none`, enforce `min-height` (`44px`) and `max-height` (`180px`) with internal vertical scrolling once capped, keep the `Ask` button accessible, and preserve the `Enter` / `Shift+Enter` + touch device contract.

#### P0-4: Quiz Source Grounding, Traceability & Post-Answer Explanation Flow
- **Affected components:**
  - Backend: `backend/app/ai/prompts/quiz_generate_v1.md`, `backend/app/ai/workflows/quiz_generation.py`, `backend/app/modules/quizzes/schemas.py`, `backend/app/modules/quizzes/service.py`
  - Frontend: `frontend/js/pages/quizzes.js`, `frontend/js/pages/study-partner.js`
- **Reproduction:** Generate a quiz and submit an attempt. `quiz_generate_v1.md` does not forbid outside knowledge, `GradedQuestionResultOut` returns raw `source_chunk_ids` without material title/page/excerpt metadata, and `renderResultView` renders no source references, no "Explain in Study Partner" action, and no "Report unsupported/incorrect question" option.
- **Root cause:** Prompt rules are permissive, `QuizGenerationWorkflow` does not check material sufficiency or hydrate source citations into `GradedQuestionResultOut`, and no context handoff or question-feedback mechanism exists.
- **Proposed fix (Backend + Frontend):**
  - **Backend (preserves existing contracts, additive fields/endpoints only):** Tighten `quiz_generate_v1.md` to require strict `<context>`-only grounding and reject/omit unsupported questions; hydrate optional `sources` (`material_title`, `page_start`, `page_end`, `snippet`) on `GradedQuestionResultOut`; add a question-report endpoint (requires approval if adding a new route/table, or record via existing `learning_events` / feedback mechanism).
  - **Frontend:** Display source references per graded question (without fabricating citations), add "Explain in Study Partner" (passing subject, topic, question, options, selected answer, and source context into `study-partner.js`), and add "Report question".

#### P0-5: Pre-existing Backend Test Failure (`test_ingestion_failure_modes_clean_up_chunks_and_vectors`)
- **Affected components:** `backend/tests/integration/test_ingestion_workflow.py:243-263`, `backend/app/rag/ingestion.py:114-133`
- **Root cause:** `TestClient` runs FastAPI `BackgroundTasks` synchronously during `POST /courses/{id}/materials`, so `m2` (`text_pdf`) is already ingested and marked `ready` before `wf_fail_emb.run(m2)` executes. `_run_locked` only claims `status == 'uploaded'` and returns `None`.
- **Proposed fix (Backend test-only):** Investigate independently without weakening assertions; isolate the background task during the mocked embedder failure step so `_FailingEmbedder` runs against an `uploaded` material.

---

### P1 — High

#### P1-1: Sidebar Branding Disappears When Collapsed
- **Affected components:** `frontend/css/base.css:373-381`, `frontend/js/shell.js:293-307`
- **Reproduction:** Click `Collapse sidebar` on desktop (`>= 1024px`). Both the IntelliLearn icon (`productMark(20)`) and wordmark disappear.
- **Root cause:** `.shell.is-sidebar-collapsed .sidebar__brand { display: none; }` hides the entire anchor instead of only `.sidebar__wordmark`.
- **Proposed fix (Frontend-only):** Keep `.sidebar__brand` visible (`productMark(20)` with `title="IntelliLearn"`), hide `.sidebar__wordmark`, and arrange the collapsed header cleanly.

#### P1-2: Study Partner & Conversations Layout Redesign
- **Affected components:** `frontend/js/pages/study-partner.js`, `frontend/css/pages.css`
- **Reproduction:** Conversation history renders as stacked `.sp-conv-item` boxes with inline `Rename` and `Delete` buttons; messages and composer sit in normal document flow rather than a cohesive AI chat workspace.
- **Root cause:** Early MVP CRUD layout (`sp-conv-item`, `sp-composer` card) was not refined into a chat-first layout.
- **Proposed fix (Frontend-only):** Compact conversation rail (clean active state, secondary rename/delete menu), bounded scrollable message thread, bottom-anchored composer, and preserved conversation CRUD + citations.

#### P1-3: Study Planner Functional Redesign
- **Affected components:** `frontend/js/pages/plan.js`, `backend/app/modules/planner/service.py`, `backend/app/modules/planner/scheduler.py`
- **Reproduction:** Plan creation hardcodes `study_weekdays: [0..6]`; active plan renders a flat task list with no topic selection, no daily/weekly timetable views, no overdue status badges, and no task editing/rescheduling UI (even though `PATCH /study-tasks/{task_id}` exists).
- **Root cause:** Frontend `plan.js` does not expose `study_weekdays`, `PATCH /study-tasks/{task_id}` (edit/reschedule), or timetable grouping; backend `StudyPlanCreate` also lacks explicit `topic_ids` filter / exam date / priority inputs if desired.
- **Proposed fix (Frontend-first + optional Backend enhancement):** Implement Today / This Week / All Tasks views, Overdue/Pending/Completed badges, weekday availability picker, task edit/reschedule modal using existing `PATCH /study-tasks/{task_id}`, and topic-level progress breakdown from real task data. Flag any new backend fields (`topic_ids`, `exam_date`) for approval before modifying API contracts.

#### P1-4: Recommendations Evidence & Actionability
- **Affected components:** `frontend/js/pages/recommendations.js`, `backend/app/modules/recommendations/service.py`
- **Reproduction:** Cards show only `#rank · topic_title`, `Priority X%`, `explanation`, and one generic link (`Go to Materials` or `Go to Quizzes`).
- **Root cause:** `recommendations.js` discards `reason_codes` and `score_components` already returned by `RecommendationOut`, and provides no Study Partner or Add-to-Study-Plan actions. Backend `refresh_recommendations` uses mastery + prerequisites + ready materials, but does not incorporate quiz mistake frequency or pending study-plan tasks.
- **Proposed fix (Frontend + Backend):** Surface `reason_codes` and `score_components` clearly with direct actions (`Practice Quiz`, `Open in Study Partner`, `Review Material`, `Add to Study Plan`); enrich backend ranking/explanations with recent quiz accuracy/mistakes and pending plan signals without breaking `RecommendationOut`.

#### P1-5: Analytics Chart Tooltips, Axis Labels & Metric Definitions
- **Affected components:** `frontend/js/pages/analytics.js:26-174`
- **Reproduction:** Hovering or focusing SVG data points/bars in `renderTrendChart` and `renderActivityChart` shows nothing; trend chart lacks X-axis labels and accuracy data markers; activity chart lacks Y-axis units; no explanation of mastery vs. accuracy is shown.
- **Root cause:** Static SVG elements have no pointer/focus/touch listeners, `tabindex="0"`, or tooltip element.
- **Proposed fix (Frontend-only):** Add accessible hover/focus/touch tooltips with exact date/attempt, topic, accuracy %, mastery %, and activity count; add axis labels, units, legend markers, and a concise metric-calculation explanation.

#### P1-6: Main Dashboard & Subject Overview Enrichment
- **Affected components:** `frontend/js/pages/courses.js`, `frontend/js/pages/course-overview.js`
- **Reproduction:** Main dashboard shows only subject cards; Subject Overview shows only 4 stat cards + topic list (with no UI to edit topics or manage prerequisites, despite `PATCH /topics/{id}` and `PUT /topics/{id}/prerequisites` existing).
- **Root cause:** Pages only fetch minimal endpoints (`listCourses` / `getCourseProgress` + `listTopics`).
- **Proposed fix (Frontend-only):** Aggregate real data from existing endpoints (`listStudyPlans`, `getAnalyticsOverview`, `listRecommendations`, `listQuizzes`) to show today's tasks, recent activity/quizzes, recommended next actions, section shortcuts, and topic prerequisite/edit controls—rendering only sections backed by actual data.

---

### P2 — Medium
- **P2-1: Playwright E2E Regression Suite:** Add `@playwright/test` (dev-only) covering navigation, sidebar collapse/drawer, composer bounds/keyboard, quiz grounding + explanation handoff, planner, recommendations, analytics tooltips, and responsive viewports (`1280×800`, `768×1024`, `390×844`) in Paper Light and Graphite Dark themes.
- **P2-2: Icon & Component Consistency:** Standardize icon usage via `frontend/js/icons.js`, eliminate unnecessary nested cards, and verify `prefers-reduced-motion` and focus visibility across all pages.

---

## 4. Backend / API Changes Requiring Approval (Before Implementation)
1. **Quiz Question Reporting (`POST /api/v1/questions/{question_id}/report` or similar):** Adding a new endpoint/table for reporting unsupported/incorrect quiz questions would extend `docs/04_API_SPECIFICATION.md` (currently 55 routes, tested by `test_openapi_contract.py`). Alternatively, if we only add optional `sources` metadata to `GradedQuestionResultOut` and tighten `quiz_generate_v1.md` + `QuizGenerationWorkflow`, existing 55-route contract tests remain intact. Please confirm whether a new report endpoint is approved or if we should keep the 55-route contract unchanged.
2. **Study Plan `topic_ids` / `exam_date` fields:** Extending `StudyPlanCreate` with optional fields is backwards-compatible, or we can implement topic-based scheduling & timetable views purely on the existing schema first.

---

## 5. Safe Implementation Sequence
1. **Frontend-only P0/P1 shell & UX fixes (no API changes):** `P0-1` (`.status-banner[hidden]`), `P0-2` (hamburger menu + Escape), `P1-1` (collapsed sidebar brand), `P0-3` + `P1-2` (Study Partner & bounded composer), `P1-5` (Analytics tooltips & labels), `P1-6` (Dashboard & Subject Overview + topic prerequisite UI).
2. **Backend + Frontend Quiz Grounding (`P0-4`) & Recommendations/Planner (`P1-3`, `P1-4`):** Tighten `quiz_generate_v1.md` + `QuizGenerationWorkflow`, hydrate source references in `GradedQuestionResultOut`, wire "Explain in Study Partner" flow, and upgrade Recommendations & Study Plan.
3. **Pre-existing Test Investigation (`P0-5`):** Fix the `TestClient`/`BackgroundTasks` race in `test_ingestion_failure_modes_clean_up_chunks_and_vectors` independently.
4. **Playwright E2E, Screenshots & Final Quality Gate:** Capture before/after screenshots, run `node --test`, `pytest` (with dev server stopped during DB tests), `ruff`, `mypy`, and Playwright across desktop/tablet/mobile and both themes.

---

## 6. Critical Self-Review & Corrections

### 6.1 Common Root Causes Across Symptoms
1. **CSS Cascade & `[hidden]` Overrides (`P0-1`, `P0-2`):** Both the persistent brown `.status-banner` strip and the visible desktop `.topbar__menu-btn` stem from `base.css`/`components.css` cascade ordering and missing `[hidden]` / specificity rules.
2. **Existing Backend Capabilities Under-Exposed in Frontend (`P1-3`, `P1-4`, `P1-6`):** `PATCH /topics/{id}`, `PUT /topics/{id}/prerequisites`, `PATCH /study-tasks/{task_id}`, `QuizCreate.material_ids`, and `RecommendationOut.{reason_codes, score_components}` already exist in the backend, but the frontend does not expose or render them.
3. **Quiz Grounding & Traceability Gap (`P0-4`):** `quiz_generate_v1.md` lacks strict context-only rules, `QuizGenerationWorkflow` does not check material sufficiency before demanding `requested_count`, and `GradedQuestionResultOut` returns raw `source_chunk_ids` without hydrated material/page/excerpt metadata.

### 6.2 Additional Findings Missed in Initial Pass
- **`quizzes.js` Material Scope & Empty-Topic Guard:** `QuizCreate` supports `material_ids`, and topics with 0 ready materials are selectable in `#qz-topic` (causing `409 no_ready_material` on submit).
- **`quizzes.js` Per-Question Timing:** `renderAttemptView` sends total elapsed quiz seconds as `time_taken_seconds` for every answered question rather than per-question delta.

### 6.3 Genuine Defects vs. Intentional Design Decisions
- **Genuine Defects:** `.status-banner` brown bar (`P0-1`), desktop hamburger scrim (`P0-2`), missing Escape/resize drawer cleanup (`P0-2`), unbounded `#sp-question` textarea (`P0-3`), off-material quiz generation & missing explanation flow (`P0-4`), collapsed sidebar hiding `productMark` (`P1-1`), and the `TestClient` `BackgroundTasks` race in `test_ingestion_failure_modes_clean_up_chunks_and_vectors` (reclassified to **P1 — Test/CI** since it is a test-harness race, not a user-facing runtime defect).
- **Intentional Design Decisions (Preserve):** Paper (`#F7F5F1`) & Graphite (`#161618`) palettes, purple/lavender accent (`#5B46B5` / `#B7A6F7`), single-user MVP (`AUTH_MODE=single_user`), deterministic server-side grading (no answer keys before submission), vanilla HTML/CSS/ES modules, and honest mastery reporting.

### 6.4 Regression Risks to Guard Against
- **`frontend/tests/composer_keyboard.test.mjs`:** Imports `handleComposerKeydown` and `isTouchPrimaryDevice` from `frontend/js/pages/study-partner.js`. Refactoring `study-partner.js` must preserve these exact exports and keyboard/touch behavior.
- **`frontend/tests/sanitize.test.mjs`:** Verifies `study-partner.js` calls `renderMarkdownLite(msg.content)` (first argument) and no `.innerHTML` is used.
- **`backend/tests/api/test_openapi_contract.py`:** Enforces the exact 55-route OpenAPI contract in `docs/04_API_SPECIFICATION.md`. Any new route (e.g., question reporting) requires explicit approval and coordinated doc/test updates; additive optional fields on `GradedQuestionResultOut` and prompt/workflow hardening do not break existing routes.
