# IntelliLearn — Bug & Fix Knowledge Base

Permanent chronological and component-indexed engineering knowledge base of every identifiable bug, regression, security defect, configuration problem, and environment incident encountered during IntelliLearn's development, along with verified fixes and regression tests.

> **Maintenance Rule (per `AGENTS.md`):** Every future confirmed bug and its verified fix must be appended to this document with a sequential `BUG-NNN` ID, root cause, fix, and regression evidence. Never record passwords, tokens, API keys, or `.env` values.

---

## 1. Executive Summary

- **Total Historical Bug Records Recovered:** **37** (`BUG-001` through `BUG-037`)
- **Fully Verified Fixes:** **37 / 37** (`36` committed or resolved operationally; `1` (`BUG-037`) fixed and test-verified in the current uncommitted working tree)
- **Known Unresolved / Deferred Technical Debt Items:** **4** (documented separately in Section 5)

| Severity | Count | Fixed | Partially Fixed | Unresolved |
|---|---:|---:|---:|---:|
| **Critical** | 3 | 3 | 0 | 0 |
| **High** | 10 | 10 | 0 | 0 |
| **Medium** | 16 | 16 | 0 | 0 |
| **Low** | 8 | 8 | 0 | 0 |
| **Total** | **37** | **37** | **0** | **0** |

---

## 2. Chronological Development Timeline

| Date | Milestone / Commit | Key Bugs Resolved |
|---|---|---|
| **2026-12-05** | Phase 1 Scaffold (`4d04ae3` → `dedbe49`) | `BUG-001`, `BUG-002` (pytest import path, PyMuPDF `fitz` warning) |
| **2026-12-06** | Phase 1–4 MVP Baseline (`dedbe49`, `922aa5a`) | `BUG-003`–`BUG-015` (structlog, DB savepoints, `setuptools` CVEs, Live Server paths, `renderMarkdownLite` crash, hybrid RAG acronym retrieval, `/health` LLM flag) |
| **2026-12-07** | Phase 0–10 Functional Debugging & A11y (`9841b43`) | `BUG-016`, `BUG-017` (shell drawer/banner, ingestion `BackgroundTasks` test race, 3 `axe-core` WCAG fixes) |
| **2026-12-08** | UX Repair & Multi-User Evolution (`9841b43`) | `BUG-018` (`#subjects-filter` height, `<legend>` layout, scheduler dedup) |
| **2026-12-13** | Auth Shell & Local Outbox (`9841b43`) | `BUG-019` (`.shell` vs `.app-shell` on `#/login`, fail-open `single_user` fallback, in-memory outbox gap) |
| **2026-12-16** | Controlled Refinement Stages 1–6 & Merge (`9841b43`, `d5af913`) | `BUG-020`–`BUG-025` (multi-user `404` isolation, multi-topic PDF visibility, prerequisite recommendation gating, unified planner split-brain, stale ES module caching, `:5500` fail-closed) |
| **2026-12-17** | Post-Merge Browser QA (`3288b4a`) | `BUG-026`–`BUG-032` (`quizzes/service.py` wrong DB engine in test mode, forgot-password outbox, toast stack obstructing Ask button, failed PDF resurrecting `General` in Analytics, 50% unassessed bar, WCAG `4.22:1` badge contrast, mid-word title break) |
| **2026-12-17** | Runtime Recovery & Final Mobile Polish (`6e7a48d`) | `BUG-033`–`BUG-036` (stale worktree Uvicorn 500s, empty course `Topics: 1` mismatch, narrow-screen horizontal scroll, form `id`/`name`/`autocomplete`) |
| **2026-12-17** | Tailscale Funnel Readiness *(uncommitted)* | `BUG-037` (`TrustedHostMiddleware` rejecting remote `*.ts.net` `Host` headers) |

---

## 3. Component-Wise Bug Index

| Component | Bug IDs |
|---|---|
| **Environment, Dependencies & Tooling** | `BUG-001`, `BUG-002`, `BUG-006`, `BUG-011`, `BUG-033` |
| **Database, Migrations & Test Hygiene** | `BUG-004`, `BUG-005`, `BUG-024`, `BUG-026` |
| **Authentication, Sessions & Outbox** | `BUG-019`, `BUG-020`, `BUG-025`, `BUG-027`, `BUG-036` |
| **Security, Isolation, CORS & Host Guards** | `BUG-005`, `BUG-020`, `BUG-037` |
| **PDF Ingestion, Topic Classification & RAG** | `BUG-009`, `BUG-013`, `BUG-014`, `BUG-016`, `BUG-021`, `BUG-024` |
| **Study Partner & LLM Integration** | `BUG-009`, `BUG-010`, `BUG-012`, `BUG-013`, `BUG-015`, `BUG-028` |
| **Quizzes, Analytics & Recommendations** | `BUG-018`, `BUG-022`, `BUG-026`, `BUG-029`, `BUG-030` |
| **Planner & Global Timetable** | `BUG-018`, `BUG-023`, `BUG-032`, `BUG-035` |
| **Frontend Shell, Routing, Responsive & A11y** | `BUG-007`, `BUG-008`, `BUG-015`, `BUG-016`, `BUG-017`, `BUG-018`, `BUG-019`, `BUG-024`, `BUG-025`, `BUG-028`, `BUG-031`, `BUG-034`, `BUG-035`, `BUG-036` |
| **Core Logging & Config** | `BUG-003`, `BUG-012`, `BUG-037` |

---

## 4. Detailed Bug Records

### BUG-001 — `pytest.exe` Failed with `ModuleNotFoundError: No module named 'app'`
- **Date / Phase:** 2026-12-05 (Phase 1 / T-101)
- **Affected Component / Files:** `backend/pyproject.toml`
- **Severity:** Medium
- **Symptoms:** Running `pytest.exe` directly failed to import `app` modules.
- **Root Cause (Verified):** `backend/pyproject.toml` lacked `pythonpath = ["."]` under `[tool.pytest.ini_options]`.
- **Implemented Fix:** Added `pythonpath = ["."]` in `backend/pyproject.toml`.
- **Verification:** `pytest -v` passed (`2 passed` in T-101).
- **Status:** Fixed | **Commit:** `dedbe49`

### BUG-002 — `import fitz` Emitted `FutureWarning` in PyMuPDF 2.2
- **Date / Phase:** 2026-12-05 (Phase 1 / T-101)
- **Affected Component / Files:** Backend PDF extraction / smoke test (`backend/tests/unit/test_smoke.py`, `backend/app/rag/extraction.py`)
- **Severity:** Low
- **Symptoms:** Importing `fitz` emitted a deprecation `FutureWarning` under `pymupdf==2.2`.
- **Root Cause (Verified):** PyMuPDF 2.2 deprecated the legacy `fitz` alias in favor of `pymupdf`.
- **Implemented Fix:** Switched imports to `import pymupdf`.
- **Verification:** `pytest -v` ran cleanly with 0 warnings.
- **Status:** Fixed | **Commit:** `dedbe49`

### BUG-003 — `structlog.get_logger(logger=name)` `TypeError` & `mypy` Dict Typing Error
- **Date / Phase:** 2026-12-06 (Phase 1 / T-102)
- **Affected Component / Files:** `backend/app/core/logging.py`
- **Severity:** Medium
- **Symptoms:** Calling `structlog.get_logger(logger=name)` raised `TypeError` (collision with `wrap_logger`'s `logger` parameter); `mypy --strict` rejected `redact_sensitive_processor` dict typing.
- **Root Cause (Verified):** Positional/keyword collision in `structlog.get_logger` and overly narrow `dict` annotation.
- **Implemented Fix:** Changed to `structlog.get_logger(module=name)` and typed `redact_sensitive_processor` with `MutableMapping[str, Any]`.
- **Verification:** `mypy app/core app/main.py` (0 issues), `pytest -v` (`17 passed`).
- **Status:** Fixed | **Commit:** `dedbe49`

### BUG-004 — `ObjectDeletedError` & Teardown `SAWarning` in DB Constraint Tests
- **Date / Phase:** 2026-12-06 (Phase 1 / T-104)
- **Affected Component / Files:** `backend/tests/integration/test_db_constraints.py`, `backend/tests/conftest.py`
- **Severity:** Low
- **Symptoms:** Accessing ORM `.id` after raw SQL `DELETE FROM materials` and `expire_all()` raised `ObjectDeletedError`; inner `db_tx.rollback()` caused `SAWarning` during fixture teardown.
- **Root Cause (Verified):** Accessing expired deleted ORM attributes and rolling back an already-inactive outer transaction.
- **Implemented Fix:** Captured `mat_id` and `src_id` prior to deletion; guarded teardown with `if transaction.is_active: transaction.rollback()`.
- **Verification:** `pytest -v` (`35 passed`, 0 warnings).
- **Status:** Fixed | **Commit:** `dedbe49`

### BUG-005 — `TestClient` `Host: testserver` Rejected & `db_tx` Savepoint Rollback Leak
- **Date / Phase:** 2026-12-06 (Phase 1 / T-105 & T-106)
- **Affected Component / Files:** `backend/app/main.py`, `backend/tests/conftest.py`
- **Severity:** Medium
- **Symptoms:** Default `TestClient(app)` sent `Host: testserver`, rejected with `400` by `TrustedHostMiddleware`; service-level `db.rollback()` on `IntegrityError` rolled back prior requests in the same test.
- **Root Cause (Verified):** Missing `base_url="http://127.0.0.1"` on `TestClient` and missing `join_transaction_mode="create_savepoint"` on `db_tx`.
- **Implemented Fix:** Configured `TestClient(app, base_url="http://127.0.0.1")`, allowed `testserver` only in `environment == "test"`, and enabled `join_transaction_mode="create_savepoint"` in `conftest.py`.
- **Verification:** `pytest -v` (`44 passed`).
- **Status:** Fixed | **Commit:** `dedbe49`

### BUG-006 — `setuptools==78.1.0` Security Advisories Reported by `pip-audit`
- **Date / Phase:** 2026-12-06 (Phase 1 / T-101 → T-106)
- **Affected Component / Files:** Project `.venv` (`setuptools`)
- **Severity:** Medium
- **Symptoms:** `pip-audit` flagged 5 advisories in `setuptools==78.1.0`.
- **Root Cause (Verified):** Outdated `setuptools` bundled in Python 3.12 venv creation.
- **Implemented Fix:** Upgraded `setuptools` from `78.1.0` to `84.2.1`.
- **Verification:** `pip check` (`No broken requirements found.`) and `pip-audit` (`setuptools` clean).
- **Status:** Fixed | **Commit:** `dedbe49` (env/tooling fix; no repo file required)

### BUG-007 — `sanitize.js` Node Test `ReferenceError` & `StaticFiles` Shadowing Ad-Hoc Test Routers
- **Date / Phase:** 2026-12-06 (Phase 1 / T-109)
- **Affected Component / Files:** `frontend/js/sanitize.js`, `backend/tests/security/test_sec5_security.py`, `backend/tests/security/test_sec6_secrets.py`, `backend/tests/api/test_frontend_shell.py`
- **Severity:** Medium
- **Symptoms:** `appendInlineNodes` threw `ReferenceError: document is not defined` in `node --test`; `StaticFiles` mounted at `/` intercepted ad-hoc test routes (`404`/`405`); `test_frontend_shell.py` matched the word `innerHTML` inside a JS comment.
- **Root Cause (Verified):** Unpassed `doc` parameter in `appendInlineNodes`, catch-all static mount precedence, and overly broad string match in shell test.
- **Implemented Fix:** Passed `doc` to `appendInlineNodes`, passed `serve_frontend=False` in ad-hoc security test fixtures, and checked `.innerHTML` property usage specifically.
- **Verification:** `node --test frontend/tests/sanitize.test.mjs` (`2 passed`), `pytest -v` (`52 passed`).
- **Status:** Fixed | **Commit:** `dedbe49`

### BUG-008 — Unstyled HTML, Stuck Loading & `/favicon.ico` 404 on Live Server (`:5500`)
- **Date / Phase:** 2026-12-06 (Phase 1 / T-109 Review)
- **Affected Component / Files:** `frontend/index.html`, `frontend/js/config.js`, `backend/tests/api/test_frontend_shell.py`
- **Severity:** High
- **Symptoms:** Opening `http://127.0.0.1:5500/frontend/index.html` returned 404 for `/css/*` and `/js/*`, leaving unstyled HTML stuck on `"Loading IntelliLearn…"`; `/favicon.ico` returned 404.
- **Root Cause (Verified):** Root-absolute paths (`/css/...`, `/js/...`) broke under subpath `/frontend/`, and no inline favicon existed.
- **Implemented Fix:** Switched to relative `./css/*.css` and `./js/router.js` paths and added `<link rel="icon" href="data:,">`. *(Note: `:5500` was later intentionally blocked as an unsupported preview origin in `BUG-025`.)*
- **Verification:** `test_frontend_shell.py` and live browser check (0 console errors).
- **Status:** Fixed | **Commit:** `dedbe49`

### BUG-009 — `render_prompt` Tuple Unpacking `DataError`, Fixture Header Stripper & Rate-Limit Cache
- **Date / Phase:** 2026-12-06 (Phase 2 / T-201–T-206)
- **Affected Component / Files:** `backend/app/ai/workflows/study_partner.py`, `backend/tests/fixtures/pdf_factory.py`, `backend/tests/security/test_sec7_injection_and_ratelimit.py`
- **Severity:** Medium
- **Symptoms:** `prompt_version` exceeded 50 chars (`DataError`) because `render_prompt` returned a 3-tuple; repeated lines in fixture PDF were stripped as headers/footers; rate-limit test hit cached `get_settings()`.
- **Root Cause (Verified):** Tuple vs object mismatch in `StudyPartnerWorkflow`, identical lines across all 4 pages of `make_header_footer_pdf`, and unpatched settings cache in `test_sec7`.
- **Implemented Fix:** Unpacked `(version, system, user)` tuple, made fixture lines page-specific, and monkeypatched `app.core.security.get_settings` + reset `limiter` in `test_sec7`.
- **Verification:** `pytest -v` (`test_study_partner.py`, `test_sec7_injection_and_ratelimit.py`, `test_extraction_cleaning.py` passing).
- **Status:** Fixed | **Commit:** `dedbe49`

### BUG-010 — Study Partner Frontend Crash: `TypeError: doc.createDocumentFragment is not a function`
- **Date / Phase:** 2026-12-06 (Post-Phase 2)
- **Affected Component / Files:** `frontend/js/pages/study-partner.js`
- **Severity:** Critical
- **Symptoms:** Rendering any assistant response in Study Partner threw `TypeError: doc.createDocumentFragment is not a function` and broke the chat UI.
- **Root Cause (Verified):** `study-partner.js` line 133 called `renderMarkdownLite(bodyEl, msg.content)` with arguments reversed (`renderMarkdownLite(rawText, doc)` expected text first and `Document` second).
- **Implemented Fix:** Updated to `bodyEl.appendChild(renderMarkdownLite(msg.content));`.
- **Verification:** Regression test `study-partner.js calls renderMarkdownLite with text as first argument` in `frontend/tests/sanitize.test.mjs` + live browser verification (`0` console errors).
- **Status:** Fixed | **Commit:** `dedbe49`

### BUG-011 — VS Code Pylance Unresolved Imports in `scripts/check_index.py` & `Offline` Banner
- **Date / Phase:** 2026-12-06 (Post-Phase 2)
- **Affected Component / Files:** `.vscode/settings.json`
- **Severity:** Low
- **Symptoms:** VS Code Pylance flagged `app.*` imports in `scripts/check_index.py`; frontend showed `Offline` when Uvicorn was not started.
- **Root Cause (Verified):** Missing `.vscode/settings.json` (`python.defaultInterpreterPath` and `python.analysis.extraPaths`); no Uvicorn listener on port `8000`.
- **Implemented Fix:** Added `.vscode/settings.json` pointing to `.venv` and `${workspaceFolder}/backend`.
- **Verification:** `.venv\Scripts\python.exe scripts/check_index.py --verbose` (`0 mismatches`).
- **Status:** Fixed | **Commit:** `dedbe49`

### BUG-012 — `/api/v1/health` Reported `llm_configured: true` for `FakeLLMProvider`
- **Date / Phase:** 2026-12-06 (Post-Phase 2 / D-01)
- **Affected Component / Files:** `backend/app/core/config.py`
- **Severity:** Low
- **Symptoms:** `GET /api/v1/health` could not distinguish a real configured LLM provider from `LLM_PROVIDER=fake`.
- **Root Cause (Verified):** `Settings.llm_configured` did not explicitly return `False` when `self.llm_provider == "fake"`.
- **Implemented Fix:** Updated `Settings.llm_configured` to return `False` for `fake` and require non-placeholder key and model for real providers.
- **Verification:** `backend/tests/unit/test_groq_provider.py` and `test_health.py`.
- **Status:** Fixed | **Commit:** `dedbe49`

### BUG-013 — Single-Material Diversity Cap Truncated Retrieval & Missing General-Knowledge Fallback
- **Date / Phase:** 2026-12-06 (Post-Phase 2 Refinement)
- **Affected Component / Files:** `backend/app/rag/retriever.py`, `backend/app/ai/workflows/study_partner.py`
- **Severity:** Medium
- **Symptoms:** Courses with a single PDF returned at most 3 chunks instead of `RETRIEVAL_TOP_K` (`6`); when `allow_general_knowledge=True` and non-empty chunks did not cover the question (`grounded=False`), the workflow did not fall back to `qa_general_v2`.
- **Root Cause (Verified):** `_DIVERSITY_MAX_PER_MATERIAL = 3` was applied unconditionally even with 1 material, and `StudyPartnerWorkflow` only triggered `qa_general` on empty retrieval.
- **Implemented Fix:** Scoped diversity cap to multi-material courses and added `qa_general_v2` fallback when `grounded=False` with `allow_general_knowledge=True`.
- **Verification:** `backend/tests/api/test_study_partner.py` and `pytest -v` (`90 passed, 1 skipped`).
- **Status:** Fixed | **Commit:** `dedbe49`

### BUG-014 — Dense-Only Retrieval Missed Short Acronyms (`FCFS`, `SJF`)
- **Date / Phase:** 2026-12-06 (Stage C)
- **Affected Component / Files:** `backend/app/rag/retriever.py`
- **Severity:** High
- **Symptoms:** Querying `"Compare FCFS and SJF."` or `"SJF"` on `OS_notes.pdf` returned 0 SJF chunks (`max_score=0.1603`).
- **Root Cause (Verified):** Pure dense cosine similarity with `all-MiniLM-L6-v2` under-scored rare domain acronyms.
- **Implemented Fix:** Added dependency-free IDF-weighted lexical scoring combined with dense score via noisy-OR (`1 - (1 - dense) * (1 - 0.65 * lexical)`).
- **Verification:** Measured improvement (`"SJF"`: `0` → `2` chunks, score `0.1603` → `0.6178`; `"Compare FCFS and SJF."`: `max_score=0.6859`) + regression test in `backend/tests/integration/test_retriever.py`.
- **Status:** Fixed | **Commit:** `dedbe49`

### BUG-015 — Study Partner Sidebar Visible `< 1024px` & Long Conversation Title Overflow
- **Date / Phase:** 2026-12-06 (Stage B)
- **Affected Component / Files:** `frontend/css/pages.css`
- **Severity:** Low
- **Symptoms:** Study Partner conversation rail remained visible on narrower screens and long conversation titles overflowed horizontally.
- **Root Cause (Verified):** Missing `< 1024px` `.sp-layout .sp-sidebar { display: none; }` rule and missing `overflow-wrap: anywhere`.
- **Implemented Fix:** Added responsive sidebar hiding and title wrapping in `pages.css`.
- **Verification:** Live browser check across desktop/mobile (`0` horizontal overflow).
- **Status:** Fixed | **Commit:** `dedbe49`

### BUG-016 — Shell Drawer/Banner Visibility Bugs & Ingestion `BackgroundTasks` Test Race
- **Date / Phase:** 2026-12-07 (Phase 0 Functional Debugging)
- **Affected Component / Files:** `frontend/js/shell.js`, `frontend/css/base.css`, `backend/tests/integration/test_ingestion_workflow.py`
- **Severity:** Medium
- **Symptoms:** `.status-banner[hidden]` remained visible due to `display: flex` specificity; desktop `.topbar__menu-btn` specificity override failed; drawer lacked `Escape`/resize focus restoration; `test_ingestion_failure_modes_clean_up_chunks_and_vectors` raced under `TestClient` `BackgroundTasks`.
- **Root Cause (Verified):** CSS specificity order in `base.css`, missing keyboard/resize cleanup in `shell.js`, and async background-task timing in test.
- **Implemented Fix:** Added explicit `.status-banner[hidden] { display: none; }`, fixed `.topbar .topbar__menu-btn` specificity, added `Escape`/resize cleanup + focus restoration, and stabilized the ingestion failure test.
- **Verification:** `pytest` (`108 passed, 1 skipped`) + Playwright `01_navigation_shell.spec.mjs`.
- **Status:** Fixed | **Commit:** `9841b43`

### BUG-017 — Three `axe-core` WCAG 2.1 AA Accessibility Violations
- **Date / Phase:** 2026-12-07 (Pre-Merge A11y Audit)
- **Affected Component / Files:** `frontend/js/shell.js`, `frontend/js/pages/analytics.js`, `frontend/tests/e2e/06_accessibility_axe.spec.mjs`
- **Severity:** Medium
- **Symptoms:** Automated `axe-core` scan flagged `label-content-name-mismatch` on `.sidebar__subject-link`, missing `aria-progressbar-name` on `.mastery-bar`, and `nested-interactive` on SVG charts.
- **Root Cause (Verified):** Mismatched `aria-label` vs visible text, unlabeled progressbar role, and interactive SVG wrapper nesting.
- **Implemented Fix:** Aligned link labels, added `aria-label` to `.mastery-bar`, and switched chart wrapper to `role="group"`.
- **Verification:** `frontend/tests/e2e/06_accessibility_axe.spec.mjs` (`0` critical/serious violations).
- **Status:** Fixed | **Commit:** `9841b43`

### BUG-018 — `#subjects-filter` `220px` Height Bug, Quiz `<legend>` Straddling & Scheduler Duplication
- **Date / Phase:** 2026-12-08 (Final UX Repair)
- **Affected Component / Files:** `frontend/js/pages/courses.js`, `frontend/css/pages.css`, `backend/app/modules/planner/scheduler.py`, `backend/app/modules/planner/service.py`
- **Severity:** Medium
- **Symptoms:** `#subjects-filter` stretched to `220px` height; quiz `<legend>` straddled fieldset borders with clipped text; `build_schedule` and `adjust_study_plan` created clumped/duplicate tasks.
- **Root Cause (Verified):** `.subjects-toolbar` inherited `analytics-section` class; `<legend>` lacked wrapping/padding CSS; scheduler lacked chronological spread and deduplication.
- **Implemented Fix:** Removed `analytics-section` from `.subjects-toolbar`, fixed `<legend>` CSS, and added chronological spread + deduplication in `scheduler.py` / `planner/service.py`.
- **Verification:** `backend/tests/unit/test_planner_scheduler_dedup.py`, `pytest` (`111 passed, 1 skipped`), Playwright (`6/6`).
- **Status:** Fixed | **Commit:** `9841b43`

### BUG-019 — Sidebar/Topbar Visible on `#/login`, Fail-Open `single_user` Fallback & Inaccessible Outbox
- **Date / Phase:** 2026-12-13 (Auth Shell & Outbox Fix)
- **Affected Component / Files:** `frontend/css/pages.css`, `frontend/index.html`, `frontend/js/{state,router,api,shell}.js`, `frontend/js/pages/auth.js`, `backend/app/core/email.py`
- **Severity:** High
- **Symptoms:** Authenticated sidebar/topbar appeared on `#/login`; `/` silently fell back to `single_user` dashboard when `/auth/mode` failed; local testers could not read in-memory `_DEV_OUTBOX` tokens without SMTP.
- **Root Cause (Verified):** CSS targeted `.app-shell.is-auth-screen` instead of `.shell.is-auth-screen`; `state.js` defaulted `authMode` to `"single_user"`; `_DEV_OUTBOX` was RAM-only.
- **Implemented Fix:** Fixed CSS selector to `.shell.is-auth-screen`, defaulted `authMode` to `"jwt"` (fail-closed) redirecting `/` to `#/login`, hid shell chrome in `renderAuthShell()`, and mirrored non-prod dev outbox emails to gitignored `data/tmp/dev_outbox.txt`.
- **Verification:** `pytest` (`8 passed` auth/security/shell) + Playwright `01_navigation_shell.spec.mjs` + live Chrome verification.
- **Status:** Fixed | **Commit:** `9841b43`

### BUG-020 — Multi-User Data Isolation Gaps & `single_user` Auth-Mode Leakage
- **Date / Phase:** 2026-12-16 (Controlled Refinement Stage 1)
- **Affected Component / Files:** `backend/app/core/{config,security}.py`, `backend/app/modules/{users,courses,topics,materials,planner,analytics}/*`, `frontend/js/{state,api,shell,router}.js`, `frontend/js/pages/{auth,materials}.js`
- **Severity:** Critical
- **Symptoms:** Default `AUTH_MODE=single_user` allowed `/auth/login` while `get_current_user()` ignored Bearer tokens (routing all accounts to `student@intellilearn.local`); foreign nested IDs returned `422` instead of `404` in `topics`, `materials`, `planner`, `global_service`, and `analytics`; `get_owned_course` omitted `Course.owner_id == user.id`; `<a href>` PDF download omitted `Authorization: Bearer`; sign-out left `currentCourse`/`sessionStorage` stale.
- **Root Cause (Verified):** Legacy single-user defaults and incomplete ownership checks on nested/optional resource IDs.
- **Implemented Fix:** Defaulted `auth_mode="jwt"`, blocked `/auth/*` (`409`) and Bearer tokens (`401`) in `single_user` mode, enforced `Course.owner_id == user.id` and `404` on all nested foreign IDs, switched PDF downloads to authenticated Blob fetch, and added `clearSessionState()`.
- **Verification:** `backend/tests/security/test_sec1_isolation.py`, `backend/tests/integration/test_two_account_e2e.py`, `frontend/tests/e2e/08_two_account_isolation.spec.mjs` (`124 passed, 1 skipped`; Playwright JWT `1 passed`).
- **Status:** Fixed | **Commit:** `9841b43`

### BUG-021 — Multi-Topic PDFs Hidden on Secondary Topics & Missed Short/Unit Headings
- **Date / Phase:** 2026-12-16 (Controlled Refinement Stage 2)
- **Affected Component / Files:** `backend/app/rag/{topic_classifier,ingestion,retriever}.py`, `backend/app/ai/workflows/quiz_generation.py`, `backend/app/modules/{topics,materials,quizzes,analytics,planner,recommendations}/*`, `frontend/js/shell.js`, `frontend/js/pages/*`
- **Severity:** High
- **Symptoms:** Secondary topics extracted from a multi-topic PDF showed `"no ready materials"` / 0 chunks in Quizzes and Study Partner; `_looks_like_heading` missed 1-word and `Unit I:` headings; unused `General` appeared everywhere.
- **Root Cause (Verified):** Queries filtered only by `Material.topic_id` instead of `DocumentChunk.topic_id` / `Topic.source_pages` / `classification_summary`.
- **Implemented Fix:** Scoped retrieval/quiz/analytics queries via `DocumentChunk.topic_id` & `source_pages`, added `TopicOut.has_ready_content`, improved heading detection + `"Review & assign topic"` modal, and added `filterDisplayTopics()`.
- **Verification:** `test_topic_classification.py`, `test_topic_intelligence.py` (`15 passed` across Stage 2 suite).
- **Status:** Fixed | **Commit:** `9841b43`

### BUG-022 — Unmet-Prerequisite Topics Recommended Prematurely & Technical Jargon in UI
- **Date / Phase:** 2026-12-16 (Controlled Refinement Stage 3)
- **Affected Component / Files:** `backend/app/modules/recommendations/{schemas,service}.py`, `frontend/js/pages/recommendations.js`
- **Severity:** Medium
- **Symptoms:** Advanced dependent topics appeared before unassessed prerequisites; explanations exposed solver jargon (`"Phase A/B/C"`, `"decay=..."`); uploaded-material and web exam evidence were blended together.
- **Root Cause (Verified):** Missing hard `blocked_by_prereq` gating in Phase A scoring and unformatted internal rationale strings.
- **Implemented Fix:** Added `blocked_by_prereq` gating, student-friendly explanations, separated `material_exam_evidence` vs `external_exam_evidence`, and auto-generated initial recommendations.
- **Verification:** `backend/tests/integration/test_adaptive_recommendations.py` (`4 passed`).
- **Status:** Fixed | **Commit:** `9841b43`

### BUG-023 — Split-Brain Legacy vs. Global Study Planner & `adjust` Deleting Skipped Sessions
- **Date / Phase:** 2026-12-16 (Controlled Refinement Stage 4)
- **Affected Component / Files:** `backend/app/modules/planner/{global_schemas,global_scheduler,global_service}.py`, `frontend/js/ui/planner-calendar.js`, `frontend/js/pages/{timetable,plan,recommendations,course-overview,courses}.js`
- **Severity:** High
- **Symptoms:** Subject Study Plan (`plan.js`) wrote legacy `StudyPlan`/`StudyTask` while Global Timetable (`timetable.js`) wrote `GlobalStudySession`, causing mismatched schedules; `adjust_global_timetable_from_today` deleted future `skipped` sessions and did not subtract completed topic minutes.
- **Root Cause (Verified):** Two separate persistence paths and missing completed-minute/skipped-session accounting in `global_scheduler.py` & `global_service.py`.
- **Implemented Fix:** Unified `#/timetable` and `#/courses/:id/plan` onto `GlobalStudySession` via `planner-calendar.js` (Day/Week/Month views), subtracted completed minutes, preserved `skipped` sessions, and enforced chronological prerequisite ordering.
- **Verification:** `frontend/tests/planner_calendar.test.mjs`, `backend/tests/integration/test_global_planner.py`, Playwright `04` & `07`.
- **Status:** Fixed | **Commit:** `9841b43`

### BUG-024 — Undefined `var(--border)`, ARIA Calendar Roles, Manual Topic Provenance & Synthetic Test-DB Contamination
- **Date / Phase:** 2026-12-16 (Controlled Refinement Stages 5–6)
- **Affected Component / Files:** `frontend/css/pages.css`, `frontend/js/ui/planner-calendar.js`, `backend/app/rag/ingestion.py`, `backend/tests/security/test_sec1_isolation.py`
- **Severity:** Medium
- **Symptoms:** Auth styles referenced undefined `var(--border)`; calendar containers triggered `aria-required-children`; manual non-default topic uploads lost `source_pages`; synthetic `alice.sec`/`bob.sec` accounts persisted in `intellilearn_test` after Playwright JWT runs, breaking subsequent `pytest` runs.
- **Root Cause (Verified):** Token typo (`--border` vs `--border-hairline`), wrong ARIA role on calendar container, `ingestion.py` not preserving manual topic provenance, and missing pre-cleanup in `test_sec1_isolation.py`.
- **Implemented Fix:** Replaced `var(--border)` with `var(--border-hairline)`, used `role="region"`, preserved `current_topic.source_pages` on manual non-default uploads, and added transactional pre-cleanup in `test_sec1_isolation.py`.
- **Verification:** `pytest` (`126 passed, 1 skipped`), Playwright `01`–`08` (`8 passed`).
- **Status:** Fixed | **Commit:** `9841b43`

### BUG-025 — Stale ES Module Browser Caching, Duplicate Sign-Out Buttons & `:5500` Silent Fallback
- **Date / Phase:** 2026-12-16 (Final UX & Routing Pass)
- **Affected Component / Files:** `backend/app/main.py`, `frontend/js/{config,shell,router,state,api}.js`, `frontend/js/pages/auth.js`
- **Severity:** High
- **Symptoms:** Browsers served stale cached ES modules; duplicate Sign Out buttons appeared in sidebar + modal + popover; Live Preview `:5500` silently routed to `:8000` (`single_user`).
- **Root Cause (Verified):** Missing `Cache-Control: no-cache` on non-API static responses, redundant UI controls, and legacy `:5500 -> :8000` fallback in `config.js`.
- **Implemented Fix:** Added `Cache-Control: no-cache` for static frontend responses in `main.py`, consolidated Sign Out into `#prefs-popover`, and failed closed on `:5500` / `file://` (`renderUnsupportedOriginPage`).
- **Verification:** `test_frontend_shell.py`, `frontend/tests/analytics_summary.test.mjs`, `pytest` (`127 passed, 1 skipped`), Playwright `01`–`08` (`9 passed`).
- **Status:** Fixed | **Commit:** `9841b43` / `d5af913`

### BUG-026 — `run_quiz_generation` Used `settings.database_url` Instead of `settings.test_database_url` in Test Mode
- **Date / Phase:** 2026-12-17 (Post-Merge QA)
- **Affected Component / Files:** `backend/app/modules/quizzes/service.py`
- **Severity:** High
- **Symptoms:** Background quiz generation in `ENVIRONMENT=test` connected to `intellilearn` instead of `intellilearn_test`, causing quiz generation to fail or miss quiz rows.
- **Root Cause (Verified):** Line 206 of `backend/app/modules/quizzes/service.py` passed `settings.database_url` to `create_engine(...)` inside `if settings.environment == "test":`.
- **Implemented Fix:** Changed to `create_engine(settings.test_database_url, pool_pre_ping=True, future=True)`.
- **Verification:** Verified via `git show 3288b4a`, `pytest` (`129 passed, 1 skipped`), and live browser quiz generation (`POST /api/v1/courses/{id}/quizzes` → `202` → `ready`).
- **Status:** Fixed | **Commit:** `3288b4a`

### BUG-027 — Password-Reset Local Outbox Helper Missing on `#/forgot-password` & Key Mismatch
- **Date / Phase:** 2026-12-17 (Post-Merge Browser QA)
- **Affected Component / Files:** `frontend/js/pages/auth.js`
- **Severity:** High
- **Symptoms:** Submitting `#/forgot-password` in `local_outbox` mode rendered no outbox helper, and `renderLocalOutboxHelper` hardcoded `#/verify-email?token=...` and read `it.link` instead of `it.verification_link`.
- **Root Cause (Verified):** `renderForgotPasswordPage` did not call `renderLocalOutboxHelper`, and `renderLocalOutboxHelper` lacked reset-route options and used the wrong response property.
- **Implemented Fix:** Parameterized `renderLocalOutboxHelper` (`actionRoute`, `actionLabel`, `matchReset`), inspected `it.verification_link` / `it.subject`, and mounted it in `renderForgotPasswordPage`.
- **Verification:** Live Chromium QA (`PHASE1_FORGOT_OUTBOX_LINK_PRESENT=true`, `PHASE1_RESET_PW=PASS`) and Final Acceptance Audit Area A.
- **Status:** Fixed | **Commit:** `3288b4a`

### BUG-028 — Lingering Persistent Error Toasts Exceeded `max 3` and Obstructed Study Partner `"Ask"` Button
- **Date / Phase:** 2026-12-17 (Post-Merge Browser QA)
- **Affected Component / Files:** `frontend/js/ui/toast.js`, `frontend/js/router.js`
- **Severity:** High
- **Symptoms:** Persistent bottom-right `.toast--error` alerts stacked past 3 across route changes and directly covered Study Partner's `"Ask"` submit button.
- **Root Cause (Verified):** `showToast()` did not enforce `max 3` (`docs/DESIGN.md §8`), and `router.js` did not clear toasts on navigation.
- **Implemented Fix:** Enforced `max 3` visible toasts in `showToast()` and added `clearToasts()` called inside `route()`.
- **Verification:** Unit test `showToast enforces max 3 stack and clearToasts removes lingering toasts` in `frontend/tests/analytics_summary.test.mjs` + browser retest (`BUG_CHECK_TOAST_OVERLAPS_ASK=false`).
- **Status:** Fixed | **Commit:** `3288b4a`

### BUG-029 — Unused Default `"General"` Topic Reappeared in Analytics After a Failed PDF Upload
- **Date / Phase:** 2026-12-17 (Post-Merge Browser QA)
- **Affected Component / Files:** `backend/app/modules/analytics/service.py`
- **Severity:** Medium
- **Symptoms:** Uploading an unreadable PDF (`qa_empty.pdf`) without selecting a topic caused `"General"` to appear in Analytics (`Weakest Topics` and `Average Mastery` denominator).
- **Root Cause (Verified):** `used_material_tids` queried `Material.topic_id` without filtering `Material.status == "ready"`, and checked `tm is None` rather than `tm is None or tm.attempts_count == 0`.
- **Implemented Fix:** Filtered `used_material_tids` by `MaterialStatus.READY` and excluded unattempted placeholder `General`.
- **Verification:** `test_analytics_overview_excludes_default_general_when_only_failed_material_uses_it` in `backend/tests/integration/test_quizzes_and_analytics.py`.
- **Status:** Fixed | **Commit:** `3288b4a`

### BUG-030 — Unassessed Topics Rendered a Misleading 50%-Filled Purple Mastery Bar
- **Date / Phase:** 2026-12-17 (Post-Merge Browser QA)
- **Affected Component / Files:** `frontend/js/pages/analytics.js`
- **Severity:** Medium
- **Symptoms:** Unassessed topics showed `"Unassessed"` alongside a 50%-filled bar from the Beta prior (`0.5`).
- **Root Cause (Verified):** `.mastery-bar__fill` width used `t.mastery_score` without checking `t.attempts_count > 0`.
- **Implemented Fix:** Added `computeTopicBarPct(topic)` returning `0` when `attempts_count === 0`.
- **Verification:** `computeTopicBarPct returns 0 for unassessed topics even when prior mastery_score is 0.5` in `frontend/tests/analytics_summary.test.mjs`.
- **Status:** Fixed | **Commit:** `3288b4a`

### BUG-031 — WCAG 2.1 AA Contrast Failure (`4.22:1`) on `.badge--danger` Inside `.card--warn`
- **Date / Phase:** 2026-12-17 (Post-Merge Browser QA)
- **Affected Component / Files:** `frontend/css/tokens.css`
- **Severity:** Medium
- **Symptoms:** `axe-core` flagged `color-contrast` (`4.22:1 < 4.5:1`) on overdue date pills inside Dashboard warning cards in Paper Light.
- **Root Cause (Verified):** Paper Light `--danger` (`#b3261e`) had insufficient contrast over `--danger-soft` layered on `--warn-soft`.
- **Implemented Fix:** Deepened Paper Light `--danger` to `#9a1f18` (`--danger-soft: rgba(154, 31, 24, 0.11)`), raising contrast above `5.2:1`.
- **Verification:** `frontend/tests/e2e/06_accessibility_axe.spec.mjs` (`7 passed` standard Playwright suite).
- **Status:** Fixed | **Commit:** `3288b4a`

### BUG-032 — Mid-Word Line Break (`"Scheduli\nng"`) in Expanded Weekly Session Detail Title
- **Date / Phase:** 2026-12-17 (Post-Merge Browser QA)
- **Affected Component / Files:** `frontend/css/pages.css`
- **Severity:** Low
- **Symptoms:** Expanding `"CPU Scheduling"` in narrow Mon–Sun Week columns broke `"Scheduling"` mid-word.
- **Root Cause (Verified):** `.calendar-week-detail__head` used a non-wrapping flex row with `word-break: break-word`.
- **Implemented Fix:** Enabled `flex-wrap: wrap`, `margin-left: auto` on close button, and `word-break: normal; overflow-wrap: break-word;`.
- **Verification:** Live Chromium visual retest (`phase3_timetable_week_light.png`).
- **Status:** Fixed | **Commit:** `3288b4a`

### BUG-033 — HTTP `500` on `/api/v1/auth/{login,register,refresh}` from Stale Worktree Uvicorn Process
- **Date / Phase:** 2026-12-17 (Runtime Incident Recovery)
- **Affected Component / Files:** Runtime process environment (`http://127.0.0.1:8010`)
- **Severity:** Critical
- **Symptoms:** Browser requests to `/api/v1/auth/{login,register,refresh}` returned HTTP `500` with PostgreSQL `FATAL: password authentication failed for user "intellilearn"`.
- **Root Cause (Verified):** A stale Uvicorn instance had been launched from the obsolete worktree (`intellilearn_functional_debugging_ui`) whose `.env` lacked valid PostgreSQL credentials, and main checkout `.env` had `AUTH_MODE=single_user`.
- **Implemented Fix:** Verified port `8010` clear and launched Uvicorn from the main checkout `.venv` with `ENVIRONMENT=test`, `AUTH_MODE=jwt`, `FRONTEND_BASE_URL=http://127.0.0.1:8010`.
- **Verification:** `GET /api/v1/health` (`200`, `db: ok`), `GET /api/v1/auth/mode` (`200`, `auth_mode: jwt`), and full 9-area browser acceptance audit (`0` HTTP `500`s).
- **Status:** Fixed (Operational) | **Commit:** N/A (runtime process fix)

### BUG-034 — Course Overview Displayed `Topics: 1` While Topics List Showed `"No topics yet..."`
- **Date / Phase:** 2026-12-17 (Final Acceptance Polish)
- **Affected Component / Files:** `frontend/js/shell.js`, `frontend/js/pages/course-overview.js`, `frontend/js/pages/courses.js`
- **Severity:** Low
- **Symptoms:** Empty courses showed `Topics: 1` in Overview and `1 topics` on Dashboard cards while hiding the placeholder `General` topic and displaying `"No topics yet..."`.
- **Root Cause (Verified):** Overview displayed raw `progress.topics_total` and Dashboard displayed raw `course.counts.topics` instead of counting `filterDisplayTopics(topics)`.
- **Implemented Fix:** Added `countDisplayTopics()` and `formatTopicCountLabel()` in `shell.js` and wired them into `course-overview.js` and `courses.js` (preserving backend API contract tests).
- **Verification:** `frontend/tests/topic_count_and_a11y.test.mjs` (`25/25` frontend unit tests) + Playwright empty-course check (`0 topics`, `Topics: 0`).
- **Status:** Fixed | **Commit:** `6e7a48d`

### BUG-035 — Horizontal Scrolling Required on `.subject-nav` and 7-Day `.calendar-week-grid` on Narrow Screens
- **Date / Phase:** 2026-12-17 (Final Acceptance Polish)
- **Affected Component / Files:** `frontend/css/base.css`, `frontend/css/pages.css`
- **Severity:** Low
- **Symptoms:** Tablet (`768px`) and mobile (`390px`, `360px`) viewports required internal horizontal scrolling on `.subject-nav` and `.calendar-week-scroll`.
- **Root Cause (Verified):** `.subject-nav` used fixed `height: 44px; overflow-x: auto;` and `.calendar-week-grid` used `display: flex; width: max-content;` below `1120px`.
- **Implemented Fix:** Added wrapped touch-friendly pill layout for `.subject-nav` (`<= 768px`) and responsive 2-column (`<= 1120px`) / 1-column (`<= 639px`) CSS Grid for `.calendar-week-grid` with `overflow-x: visible`.
- **Verification:** Playwright 4-viewport (`1440×900`, `768×1024`, `390×844`, `360×800`) × 2-theme matrix (`44/44` checks, `0` page/nav/calendar overflows).
- **Status:** Fixed | **Commit:** `6e7a48d`

### BUG-036 — Missing `id`/`name` on Filter `<select>` Controls & Missing `autocomplete` on `#auth-reset-pw`
- **Date / Phase:** 2026-12-17 (Final Acceptance Polish)
- **Affected Component / Files:** `frontend/js/ui/planner-calendar.js`, `frontend/js/pages/{quizzes,study-partner,auth}.js`
- **Severity:** Low
- **Symptoms:** Chrome DevTools Issues panel flagged missing `id`/`name` on filter `<select>` elements and missing `autocomplete` on `#auth-reset-pw`.
- **Root Cause (Verified):** Toolbar/modal `<select>` elements omitted `id`/`name`, and `#auth-reset-pw` omitted `autocomplete="new-password"`.
- **Implemented Fix:** Added `id` and `name` to all filter/modal `<select>` elements and `autocomplete` + `name` attributes to auth password, email, and token fields.
- **Verification:** Playwright DOM audit across all 44 checks (`0` `<select>`s missing `id`/`name`; all password inputs verified with `autocomplete`).
- **Status:** Fixed | **Commit:** `6e7a48d`

### BUG-037 — Hardcoded `TrustedHostMiddleware` Allow-List Rejected Remote Reverse-Proxy `Host` Headers
- **Date / Phase:** 2026-12-17 (Tailscale Funnel Readiness)
- **Affected Component / Files:** `backend/app/core/config.py`, `backend/app/core/security.py`, `.env.example`, `docs/07_SECURITY.md`
- **Severity:** High (Blocked remote HTTPS access via Tailscale Funnel)
- **Symptoms:** `_allowed_hosts()` in `security.py` hardcoded `["localhost", "127.0.0.1", "[::1]"]`, causing `TrustedHostMiddleware` to reject any remote hostname (e.g., `<node>.<tailnet>.ts.net`) with `400 Invalid host header`.
- **Root Cause (Verified):** No configurable `ALLOWED_HOSTS` setting existed on `Settings`.
- **Implemented Fix:** Added `allowed_hosts: str = ""`, `allowed_hosts_list`, production wildcard `*` refusal in `validate_runtime()`, and merged `settings.allowed_hosts_list` in `_allowed_hosts()`.
- **Verification:** Added tests in `backend/tests/unit/test_config.py` and `backend/tests/security/test_sec5_security.py`; `pytest` (`94 passed, 1 skipped`), `ruff`, and `mypy` all passed.
- **Status:** Fixed *(uncommitted in current working tree)* | **Commit:** Pending commit

---

## 5. Known Limitations & Unresolved Issues

1. **Transitive `filelock==4.2.4` Advisories (Unresolved Technical Debt):** `pip-audit` reported 30 advisories (`CVE-2026-144333..144405`, fixed in `4.2.12`/`4.3.0`). Left un-upgraded pending explicit dependency approval (`PROJECT_ENGINEERING_LOG.md`).
2. **Single-Worker FAISS Locking:** In-process `FaissVectorStore` locks require `--workers 1`; multi-worker or multi-instance cloud scaling requires swapping `VectorStore` to `PgVectorStore` (`docs/02_ARCHITECTURE.md §10`).
3. **Live Tailscale Funnel & SMTP End-to-End Not Yet Executed:** `tailscale` CLI is not yet installed on the Windows host, and the isolated `intellilearn_staging` DB + live SMTP + Funnel HTTPS smoke test remain to be executed before partner access (`docs/STAGING_DEPLOYMENT_READINESS.md §6`).
4. **Deferred Scope (Not Bugs):** `T-207` Study Partner `summarize` mode, `T-401`–`T-403` ML model training/promotion (gated on D-05), React migration, and lecture audio/video capture.

---

## 6. Regression Tests & How to Rerun Them

- **Backend unit, security, auth & two-account isolation (safe — `db_tx` rolled back):**
  ```powershell
  $env:PYTHONPATH = "backend"
  .\.venv\Scripts\python.exe -m pytest backend/tests/unit/ backend/tests/security/ backend/tests/api/test_auth.py backend/tests/api/test_courses_topics.py backend/tests/api/test_frontend_shell.py backend/tests/integration/test_two_account_e2e.py -q
  ```
- **Frontend unit tests (zero DB impact):**
  ```powershell
  cd frontend
  npm run test:unit
  ```
- **Backend lint, format & type checks:**
  ```powershell
  .\.venv\Scripts\ruff.exe check backend/app backend/tests
  .\.venv\Scripts\ruff.exe format --check backend/app backend/tests
  cd backend; ..\.venv\Scripts\mypy.exe app
  ```
- **Playwright E2E suites (run only against a disposable test database, not a preserved acceptance DB):**
  ```powershell
  cd frontend
  npx playwright test --reporter=list
  npx playwright test --config=playwright.jwt.config.mjs --reporter=list
  ```

---

## 7. Lessons Learned & Recurring Root-Cause Patterns

1. **Test-mode vs. production DB/env selection drift (`BUG-020`, `BUG-026`, `BUG-033`):** Every background task and secondary engine factory must go through the single centralized DB-selection helper (`get_engine()` / `test_database_url` when `environment == "test"`) rather than reading `settings.database_url` directly.
2. **Placeholder `"General"` topic leakage (`BUG-021`, `BUG-029`, `BUG-034`):** Keeping an internal default topic row for DB/API compatibility requires consistent display filtering (`filterDisplayTopics` / `countDisplayTopics`) and `Material.status == "ready"` filtering across every consumer (Overview, Dashboard, Analytics, Quizzes, Recommendations, Planner).
3. **Fail-open defaults create security & UX surprises (`BUG-019`, `BUG-020`, `BUG-025`):** Auth mode and preview origins must always fail closed (`AUTH_MODE=jwt` default, explicit rejection of `:5500`/`file://`, explicit `ALLOWED_HOSTS` with wildcard `*` refused in production).
4. **Pure dense retrieval struggles with short domain acronyms (`BUG-014`):** Combining dense embeddings with lightweight IDF lexical scoring dramatically improves recall on short technical terms (`FCFS`, `SJF`) without adding infrastructure dependencies.
5. **Automated `axe-core` & multi-viewport Playwright checks catch subtle regressions early (`BUG-017`, `BUG-024`, `BUG-031`, `BUG-035`, `BUG-036`):** Contrast stacking (`.badge--danger` on `.card--warn`), responsive scroll traps, and form accessibility attributes are best enforced continuously in automated browser checks.
