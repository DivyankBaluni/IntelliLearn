# IntelliLearn — Product Acceptance Matrix

| Stage | Criterion | Status | Verification Evidence |
|---|---|---|---|
| **Stage 0** | Current architecture map exists | PASS | `docs/PRODUCT_ARCHITECTURE.md` |
| **Stage 0** | Every major requirement mapped to existing or planned component | PASS | `docs/PRODUCT_REQUIREMENTS_SPECIFICATION.md` & `docs/PRODUCT_ARCHITECTURE.md` |
| **Stage 0** | Existing regressions & technical debt documented | PASS | `docs/MASTER_PRODUCT_EXECUTION_TRACKER.md` |
| **Stage 0** | Baseline test suite executed | PASS | `ruff` (138 files), `mypy` (91 files), `node --test` (11/11), `pytest` (108/111, 3 DB hygiene failures documented) |
| **Stage 1** | Email registration, verification, login, logout, password reset | PASS | `tests/api/test_auth.py` + `frontend/js/pages/auth.js` |
| **Stage 1** | Cross-user data isolation verified via API & automated tests | PASS | `tests/security/test_sec1_isolation.py` (`test_sec1_jwt_multi_user_full_isolation`) |
| **Stage 1** | Reversible PostgreSQL migrations on fresh & existing DB | PASS | `alembic` `0002_multi_user_auth` upgrade/downgrade/check + `tests/integration/test_db_constraints.py` (28 passed) |
| **Stage 2** | Meaningful topics/subtopics extracted from PDFs (no silent "General") | PASS | `app/rag/topic_classifier.py`, `test_topic_classification.py` |
| **Stage 2** | Duplicate detection/merge & user review/correction | PASS | `POST /topics/{id}/merge`, `PATCH /topics/{id}`, `test_topic_intelligence.py` |
| **Stage 2** | Two-channel exam relevance (material vs web-search evidence) | PASS | `material_exam_evidence` + `app/rag/exam_evidence.py`, `test_topic_classification.py` |
| **Stage 3** | Initial recommendations without quiz history (Phase A) | PASS | `test_adaptive_recommendations_progress_from_phase_a_to_c` |
| **Stage 3** | Adaptive progression & traceable explanations (Phase B/C) | PASS | `recommendations/service.py`, `recommendations.js`, `test_adaptive_recommendations.py` |
| **Stage 4** | Hybrid weekly + date-exception availability persisted | PASS | `GET/PUT /availability/*`, `test_global_planner.py` |
| **Stage 4** | Global multi-subject timetable without overlaps; Adjust from today | PASS | `global_scheduler.py`, `timetable.js`, `test_global_planner.py` |
| **Stage 5** | End-to-end learning loop connected with consistent topic IDs | PASS | `test_learning_loop_e2e.py` (`test_complete_learning_loop_end_to_end`) |
| **Stage 6** | UI/UX refined across all 10 priority areas, both themes, responsive | PASS | `auth.js`, `courses.js`, `course-overview.js`, `recommendations.js`, `timetable.js`, `pages.css` |
| **Stage 7** | Security, reliability, and performance checks pass | PASS | `tests/security/*` + `test_api_contract.py` + `test_layering.py` (18 passed) |
| **Stage 8** | Two-account E2E & Playwright multi-viewport verification pass | PASS | `test_two_account_e2e.py` + 7 Playwright specs (`1440x900`, `1366x768`, `768x1024`, `390x844`, Light & Dark, `axe-core`) |
| **Stage 9** | Final quality gate & documentation release prep | PASS | `ruff` (156 files), `mypy` (98 files), `pytest` (122 passed, 1 skipped), `node --test` (11/11), Playwright (7/7) |
| **Issue 1** | Compact Weekly Timetable session cards, `•••` menu, Mon–Sun responsive strip | PASS | `planner-calendar.js`, `pages.css`, `planner_calendar.test.mjs` (`6/6`), Playwright `04`/`05`/`06`/`07` |
| **Issue 2** | Analytics overall summary, 5 weakest topics, collapsible full breakdown, trend | PASS | `analytics.js`, `analytics_summary.test.mjs` (`2/2`), Playwright `04`/`06` |
| **Issue 3** | Clear non-prod local-outbox email verification, prod `404` lock, SMTP `503` guard | PASS | `email.py`, `users/*`, `auth.js`, `test_auth.py` (`127 passed, 1 skipped` full pytest) |
| **Issue 4** | Prominent Account menu Sign out, immediate DOM/cookie cleanup, Back-button protection | PASS | `shell.js`, `router.js`, `pages.css`, Playwright `08_two_account_isolation` |
| **Issue 5** | Auth-first `index.html`, `#/login` default, protected route guard + deep-link restore | PASS | `index.html`, `state.js`, `router.js`, `api.js`, `auth.js`, Playwright `08_two_account_isolation` |
| **Release Pass 1** | Compact Month-like Week timetable entries + expandable inline `.calendar-week-detail` & Open day | PASS | `planner-calendar.js`, `pages.css`, Playwright `04`/`07` |
| **Release Pass 2** | Canonical Analytics delivery (`Cache-Control: no-cache` on static UI) & cross-account parity | PASS | `main.py`, `analytics.js`, `test_frontend_shell.py`, Playwright `04`/`08` |
| **Release Pass 3** | Single visible Sign out strictly inside Account/Profile menu; no duplicate sidebar/modal Sign out | PASS | `shell.js`, Playwright `08_two_account_isolation` |
| **Release Pass 4** | Clean Day/Week/Month segmented buttons without unwanted underline on Study Plan & Timetable | PASS | `planner-calendar.js`, `pages.css`, Playwright `04` |
| **Release Pass 5** | Auth-first `/` & `/index.html`, same-user `postLoginRedirect` check, fail-closed `:5500` & `file://` block | PASS | `config.js`, `router.js`, `state.js`, `api.js`, `auth.js`, Playwright `08`, `analytics_summary.test.mjs` |
