# IntelliLearn — Project Engineering Log

Chronological engineering history of IntelliLearn from initial scaffold through final submission.

## Logging Rules
- Maintain chronological order; append new entries rather than rewriting or erasing past history.
- Distinguish **verified fixes** (observed test/command pass) from **proposed fixes**.
- Record actual command outputs, test counts, file paths, and task IDs — never assumptions.
- Explicitly capture meaningful failed implementation/test attempts, exact error messages, root causes, fixes, countermeasures, replaced implementations, and regression impact (not just final passing runs). Never fabricate historical details.
- **Never** record passwords, API keys, tokens, `.env` values, or other secrets.

---

## Baseline & Chronological Entries

### [Phase 1 / T-101] Repo Scaffold, Dependency Verification & Git Setup
- **Date:** 2026-12-05
- **Status:** Completed
- **Changes & Files Created:**
  - Reconciled capacity table in [docs/09_ROADMAP_AND_TASKS.md](docs/09_ROADMAP_AND_TASKS.md) §5 (Phase 2 capacity `10 h`, total `50 h`, shortfall `9.0 h` / `~18%`) to match `docs/09` §3, `docs/11_DECISIONS_AND_RISKS.md`, and `PACKAGE_MANIFEST.md`.
  - Created project-local `.venv` on `Python 3.12.8` (Windows); verified Windows wheels for `torch==2.15.0+cpu`, `numpy==2.5.5`, `faiss-cpu==1.16.1`, `sentence-transformers==6.3.0`, `pymupdf==2.2`, `scikit-learn==1.9.1`, `pandas==3.1.2`, `joblib==1.6.0`, `fastapi==0.165.2`, `sqlalchemy==2.1.10`, `alembic==1.20.1`, `psycopg[binary]==3.3.9`, and dev tools.
  - Created [backend/requirements.txt](backend/requirements.txt), [backend/requirements-dev.txt](backend/requirements-dev.txt), [backend/pyproject.toml](backend/pyproject.toml), [.pre-commit-config.yaml](.pre-commit-config.yaml), [.github/workflows/ci.yml](.github/workflows/ci.yml), minimal [backend/app/main.py](backend/app/main.py), [backend/tests/conftest.py](backend/tests/conftest.py), [backend/tests/unit/test_smoke.py](backend/tests/unit/test_smoke.py), and [backend/tests/TRACEABILITY.md](backend/tests/TRACEABILITY.md).
  - Initialized standalone Git repo on `main` (`origin`: `https://github.com/DivyankBaluni/IntelliLearn`) and installed `pre-commit` (`gitleaks` + `ruff`).
- **Problems & Fixes (Verified):**
  - `pytest.exe` initially failed with `ModuleNotFoundError: No module named 'app'` -> fixed by setting `pythonpath = ["."]` in [backend/pyproject.toml](backend/pyproject.toml).
  - `import fitz` emitted a `FutureWarning` in PyMuPDF 2.2 -> switched to `import pymupdf`.
- **Checks & Actual Output:**
  - `pip check`: `No broken requirements found.`
  - `pytest -v`: `2 passed in 18.37s`; `ruff check .` & `ruff format --check .` clean; `mypy app/core app/main.py` clean.
  - `pip-audit`: flagged 5 advisories in `setuptools==78.1.0` (deferred for justified upgrade; resolved after T-106) and skipped `torch (2.15.0+cpu)` (non-PyPI CPU wheel).
  - GitHub Actions CI workflow was reviewed for structural alignment; not executed remotely.

---

### [Phase 1 / Environment] Native PostgreSQL 19 Setup
- **Date:** 2026-12-06
- **Status:** Completed
- **Summary:**
  - Verified Windows service `postgresql-x64-19` running, `C:\Program Files\PostgreSQL\19\bin\psql.exe` (`psql 19.0`), and port `5432` listening.
  - Created git-ignored `.env` from [.env.example](.env.example); user created non-superuser role `intellilearn` and databases `intellilearn` and `intellilearn_test`.
  - Verified `psycopg` connectivity to both `DATABASE_URL` (`intellilearn`) and `TEST_DATABASE_URL` (`intellilearn_test`).

---

### [Phase 1 / T-102] Core Infrastructure (`core/`), Middleware & `SYS-1 /health`
- **Date:** 2026-12-06
- **Status:** Completed
- **Files Created / Modified:**
  - [backend/app/core/config.py](backend/app/core/config.py): `Settings` (50 `.env.example` fields), `SecretStr` secrets, `ensure_data_dirs()`, and `validate_runtime()` (`SEC-9` production startup refusals).
  - [backend/app/core/logging.py](backend/app/core/logging.py): `structlog` JSON logging with `redact_sensitive_processor` (`SEC-6`).
  - [backend/app/core/errors.py](backend/app/core/errors.py): `AppError` hierarchy and central JSON error envelope handlers.
  - [backend/app/core/db.py](backend/app/core/db.py): Sync SQLAlchemy 2.0 `Base`, engine/session factory, `get_db()`, `check_db_health()`.
  - [backend/app/main.py](backend/app/main.py): Lifespan, `X-Request-ID` + security headers middleware, CORS, and `GET /api/v1/health` (`SYS-1`).
  - Tests: [backend/tests/unit/test_config.py](backend/tests/unit/test_config.py), [backend/tests/security/test_sec6_secrets.py](backend/tests/security/test_sec6_secrets.py), [backend/tests/api/test_health.py](backend/tests/api/test_health.py).
- **Problems & Fixes (Verified):**
  - `structlog.get_logger(logger=name)` raised `TypeError` (collided with `wrap_logger` param) -> changed to `structlog.get_logger(module=name)`.
  - `mypy --strict` flagged `redact_sensitive_processor` dict type -> updated signature to `MutableMapping[str, Any]`.
- **Checks & Actual Output:**
  - `ruff check .`, `ruff format --check .` (`13 files`), `mypy app/core app/main.py` (`6 source files`), `pytest -v`: `17 passed in 47.14s`.

---

### [Phase 1 / T-103] ORM Models & Core Enums (21 Tables)
- **Date:** 2026-12-06
- **Status:** Completed
- **Files Created:**
  - [backend/app/core/enums.py](backend/app/core/enums.py): 26 `StrEnum` classes mirroring `docs/03_DATABASE.md` §4 (`QuizDifficulty` + `QuestionDifficulty` split).
  - All 21 SQLAlchemy 2.0 `Mapped[]` models across `backend/app/modules/{users,courses,topics,materials,study_partner,quizzes,analytics,recommendations,planner,ml_registry}/models.py`, registered via [backend/app/modules/__init__.py](backend/app/modules/__init__.py).
  - [backend/tests/unit/test_models.py](backend/tests/unit/test_models.py).
- **Notes / Decisions:**
  - `Message.metadata_` maps to DB column `"metadata"` to avoid shadowing `DeclarativeBase.metadata`.
  - Self-referential `Topic` relationships use explicit `primaryjoin` and `overlaps="course,topics"` to avoid `SAWarning`.
- **Checks & Actual Output:**
  - `ruff check .`, `ruff format --check .` (`36 files`), `mypy app/core app/main.py app/modules` (`28 source files`), `pytest -v`: `22 passed in 30.90s`.

---

### [Phase 1 / T-104 + DB Validation] Alembic Initial Migration & PostgreSQL Constraint/Cascade Tests
- **Date:** 2026-12-06
- **Status:** Completed
- **Files Created / Modified:**
  - [backend/alembic.ini](backend/alembic.ini), [backend/alembic/env.py](backend/alembic/env.py), [backend/alembic/versions/0001_initial_initial_schema.py](backend/alembic/versions/0001_initial_initial_schema.py) (revision `0001_initial`, all 21 tables, partial/expression indexes, composite FKs, `Identity(always=True)`).
  - [backend/tests/conftest.py](backend/tests/conftest.py) (`db_tx` fixture) and [backend/tests/integration/test_db_constraints.py](backend/tests/integration/test_db_constraints.py).
- **Problems & Fixes (Verified):**
  - Accessing `mat.id` after raw SQL `DELETE FROM materials` and `db_tx.expire_all()` raised `ObjectDeletedError` -> captured `mat_id` and `src_id` prior to deletion.
  - Inner `db_tx.rollback()` caused `SAWarning` during fixture teardown -> guarded with `if transaction.is_active: transaction.rollback()`.
- **Checks & Actual Output:**
  - `intellilearn_test`: `alembic upgrade head` -> `downgrade base` -> `upgrade head` -> `alembic check` (`No new upgrade operations detected.`).
  - `intellilearn`: `alembic upgrade head` -> `current` (`0001_initial (head)`) -> `alembic check` (`No new upgrade operations detected.`).
  - `ruff check .`, `ruff format --check .` (`39 files`), `mypy` (`28 source files`), `pytest -v`: `35 passed in 25.96s` (0 warnings).

---

### [Phase 1 / T-105 & T-106 + `pip-audit` Revisit] Core Security, Courses/Topics CRUD & `setuptools` Upgrade
- **Date:** 2026-12-06
- **Status:** Completed
- **Files Created / Modified:**
  - **T-105:** [backend/app/core/security.py](backend/app/core/security.py), `backend/app/modules/users/{schemas,service,router}.py` (`SYS-2 /users/me`), [backend/tests/security/test_sec5_security.py](backend/tests/security/test_sec5_security.py), [backend/tests/api/test_users.py](backend/tests/api/test_users.py).
  - **T-106:** [backend/app/core/pagination.py](backend/app/core/pagination.py), `backend/app/modules/courses/{schemas,service,router}.py` (`CRS-1..6`), `backend/app/modules/topics/{schemas,service,router}.py` (`TOP-1..6`), [backend/tests/api/test_courses_topics.py](backend/tests/api/test_courses_topics.py), [backend/tests/security/test_sec1_isolation.py](backend/tests/security/test_sec1_isolation.py).
- **Problems & Fixes (Verified):**
  - `TestClient(app)` defaulted to `Host: testserver`, rejected by `TrustedHostMiddleware` -> updated `create_app(settings=...)` and `TestClient(app, base_url="http://127.0.0.1")`.
  - `db_tx` without `join_transaction_mode="create_savepoint"` caused service-level `db.rollback()` on `IntegrityError` to roll back prior committed requests in the same test -> added `join_transaction_mode="create_savepoint"` in [backend/tests/conftest.py](backend/tests/conftest.py).
  - Upgraded `setuptools` `78.1.0` -> `84.2.1` to resolve T-101 `pip-audit` advisories.
- **Checks & Actual Output:**
  - `pip check`: `No broken requirements found.`
  - `pip-audit`: `setuptools` clean; reported 30 advisories in transitive `filelock==4.2.4` (fixed in `4.2.12`/`4.3.0`, left untouched) and skipped `torch (2.15.0+cpu)`.
  - `ruff check .`, `ruff format --check .` (`54 files`), `mypy` (`39 source files`), `pytest -v`: `44 passed in 29.42s`.
- **Unresolved Issues / Technical Debt:**
  - `filelock==4.2.4` carries 30 `pip-audit` advisories (`CVE-2026-144333..144405`, fixed in `4.2.12`/`4.3.0`). Reverse dependency inspection shows `huggingface-hub 2.6.0` (`>=3.10.0`), `python-discovery 1.9.10` (`>=3.16.1`), `torch 2.15.0+cpu` (`filelock`), and `virtualenv 21.16.0` (`<5,>=3.24.2`) all allow `4.3.0`. Left un-upgraded pending explicit approval.

---

### [Phase 1 / T-107] Materials Upload, Validation & Storage (`MAT-1..5, 7`)
- **Date:** 2026-12-06
- **Status:** Completed
- **Files Created / Modified:**
  - [backend/app/core/events.py](backend/app/core/events.py): `record_event(...)` append-only helper for `learning_events`.
  - [backend/app/modules/materials/schemas.py](backend/app/modules/materials/schemas.py): `MaterialOut` (omits `storage_path`), `MaterialUpdate`.
  - [backend/app/modules/materials/pdf_probe.py](backend/app/modules/materials/pdf_probe.py): `probe_pdf_in_subprocess(...)` validating PDF integrity, encryption, and page limit in an isolated subprocess.
  - [backend/app/modules/materials/service.py](backend/app/modules/materials/service.py): `get_owned_material`, `sanitize_filename`, `register_upload` (streamed size cap, `.pdf` + MIME + `%PDF-` magic bytes, SHA-256 duplicate check, subprocess probe, atomic move to `uploads/<user_id>/<course_id>/<material_id>.pdf`), `list_materials`, `get_material` (`?track=true`), `update_material` (`material_busy` when `processing`), `delete_material`, `get_material_file_info`.
  - [backend/app/modules/materials/router.py](backend/app/modules/materials/router.py): `MAT-1..5, 7` endpoints; registered in [backend/app/main.py](backend/app/main.py).
  - Tests: [backend/tests/api/test_materials.py](backend/tests/api/test_materials.py), [backend/tests/security/test_sec2_upload.py](backend/tests/security/test_sec2_upload.py), and extended [backend/tests/security/test_sec1_isolation.py](backend/tests/security/test_sec1_isolation.py).
- **Code Reuse & Refactoring Audit:**
  - Reused `get_owned_course`, `PageOut`, `AppError` subclasses, and `Settings` limits; introduced shared `core/events.py::record_event` to avoid duplicating `LearningEvent` inserts across modules. No duplicate business logic or circular imports.
- **Problems & Fixes (Verified):**
  - Initial `ruff check` flagged 1 `E501` line-length issue in `test_sec2_upload.py` and 6 import-sort (`I001`) items -> resolved via `ruff check --fix` and `ruff format` (re-verified clean).
- **Checks & Actual Output:**
  - `ruff check .`: `All checks passed!`
  - `ruff format --check .`: `61 files already formatted`
  - `mypy app/core app/main.py app/modules`: `Success: no issues found in 44 source files`
  - `pytest -v`: `46 passed in 37.54s` (0 failures)

---

### [Phase 1 / T-108] LLM Provider Abstraction, `FakeLLMProvider`, Prompts & Structured Validation
- **Date:** 2026-12-06
- **Status:** Completed (real provider adapter deferred pending Decision D-01)
- **Files Created:**
  - [backend/app/ai/__init__.py](backend/app/ai/__init__.py), [backend/app/ai/llm/__init__.py](backend/app/ai/llm/__init__.py), [backend/app/ai/llm/providers/__init__.py](backend/app/ai/llm/providers/__init__.py), [backend/app/ai/prompts/__init__.py](backend/app/ai/prompts/__init__.py)
  - [backend/app/ai/llm/base.py](backend/app/ai/llm/base.py): `ChatMessage`, `LLMResult`, `LLMError` hierarchy (`LLMNotConfigured`, `LLMTimeout`, `LLMRateLimited`, `LLMUpstreamError`, `LLMContentBlocked`, `LLMInvalidOutput`), and `@runtime_checkable` `LLMProvider` `Protocol`.
  - [backend/app/ai/llm/providers/fake.py](backend/app/ai/llm/providers/fake.py): deterministic, scriptable `FakeLLMProvider` (`script()`, `reset()`, `calls` audit list).
  - [backend/app/ai/llm/factory.py](backend/app/ai/llm/factory.py): `get_llm_provider(settings)` returning `FakeLLMProvider` for `fake` and raising `LLMNotConfigured` for unconfigured/pending D-01 real providers.
  - [backend/app/ai/llm/structured.py](backend/app/ai/llm/structured.py): `parse_and_validate(...)` with Pydantic + domain validators and bounded repair (`max_repairs=1`).
  - [backend/app/ai/prompts/loader.py](backend/app/ai/prompts/loader.py): `load_prompt`, `render_prompt`, `escape_xml_data` (`<`/`>` escaping), plus [CHANGELOG.md](backend/app/ai/prompts/CHANGELOG.md) and 5 template skeletons (`qa_v1.md`, `summarize_v1.md`, `explain_v1.md`, `quiz_generate_v1.md`, `plan_wording_v1.md`).
  - [backend/tests/unit/test_llm_abstraction.py](backend/tests/unit/test_llm_abstraction.py)
- **Code Reuse & Refactoring Audit:**
  - Reused `Settings` (`llm_provider`, `llm_configured`, `environment`) in `factory.py`; kept `app/ai` 100% framework-agnostic (zero FastAPI/router/service imports per `docs/02` §7 rule 4). No duplicate logic or circular dependencies.
- **Problems & Fixes (Verified):**
  - Initial `ruff` check flagged `N818` on spec-defined exception names (`LLMNotConfigured`, `LLMTimeout`, `LLMRateLimited`, `LLMContentBlocked`, `LLMInvalidOutput`), `UP047` on `parse_and_validate` `TypeVar`, and `E501` in `test_llm_abstraction.py` -> added targeted `# noqa: N818` for spec-mandated names, migrated `parse_and_validate` to PEP 695 `[TModel: BaseModel]`, and wrapped the docstring line.
- **Checks & Actual Output:**
  - `ruff check .`: `All checks passed!`
  - `ruff format --check .`: `77 files already formatted`
  - `mypy app/core app/main.py app/modules app/ai`: `Success: no issues found in 53 source files`
  - `pytest -v`: `51 passed in 48.86s` (0 failures)
- **Unresolved / Deferred:**
  - Real LLM provider adapter (`gemini | openai | anthropic`) remains unimplemented until Decision **D-01** is resolved.

---

### [Phase 1 / T-109] Frontend Shell (HTML5, CSS3, Vanilla JS ES Modules)
- **Date:** 2026-12-06
- **Status:** Completed (Gate G1 ready for review)
- **Files Created / Modified:**
  - [frontend/index.html](frontend/index.html)
  - CSS: [frontend/css/tokens.css](frontend/css/tokens.css), [base.css](frontend/css/base.css), [components.css](frontend/css/components.css), [pages.css](frontend/css/pages.css)
  - JS Core & UI: [frontend/js/config.js](frontend/js/config.js), [sanitize.js](frontend/js/sanitize.js), [api.js](frontend/js/api.js), [state.js](frontend/js/state.js), [router.js](frontend/js/router.js), [ui/toast.js](frontend/js/ui/toast.js), [ui/modal.js](frontend/js/ui/modal.js), [ui/form.js](frontend/js/ui/form.js)
  - JS Pages: [frontend/js/pages/courses.js](frontend/js/pages/courses.js), [course-overview.js](frontend/js/pages/course-overview.js), [materials.js](frontend/js/pages/materials.js)
  - Backend static mount & CSP: [backend/app/main.py](backend/app/main.py) (`SERVE_FRONTEND=true` mounts `./frontend` at `/`, adds `Content-Security-Policy` header)
  - Tests: [frontend/tests/sanitize.test.mjs](frontend/tests/sanitize.test.mjs), [backend/tests/api/test_frontend_shell.py](backend/tests/api/test_frontend_shell.py), and updated [backend/tests/security/test_sec5_security.py](backend/tests/security/test_sec5_security.py) & [test_sec6_secrets.py](backend/tests/security/test_sec6_secrets.py) (`serve_frontend=False` for ad-hoc test routers).
- **Code Reuse & Refactoring Audit:**
  - Single `fetch` site in `api.js`; shared DOM builder (`el`, `clearEl`) and `renderMarkdownLite` in `sanitize.js` (zero `.innerHTML` usage); shared `toast.js`, `modal.js`, `form.js` across all pages. No duplicate logic or frameworks.
- **Problems & Fixes (Verified):**
  1. `appendInlineNodes` in `sanitize.js` referenced global `document`, failing in `node --test` (`ReferenceError: document is not defined`) -> passed `doc` parameter through `appendInlineNodes(parent, text, doc)`.
  2. Mounting `StaticFiles` at `"/"` inside `create_app()` intercepted ad-hoc test routers appended after `create_app()` (`405`/`404` in `test_sec5` and `test_sec6`) -> passed `serve_frontend=False` in those ad-hoc test fixtures.
  3. `test_frontend_shell.py` matched the word `innerHTML` in a comment in `sanitize.js` -> checked for `.innerHTML` property usage instead.
- **Checks & Actual Output:**
  - `node --test frontend/tests/sanitize.test.mjs`: `2 passed, 0 failed` (`SEC-8` XSS inert + safe Markdown links).
  - `node --check` on all 11 `.js` files: exit code `0`.
  - `ruff check .`: `All checks passed!`; `ruff format --check .`: `78 files already formatted`.
  - `mypy app/core app/main.py app/modules app/ai`: `Success: no issues found in 53 source files`.
  - `pytest -v`: `52 passed in 64.15s` (0 failures).
- **Limitations:**
  - Interactive browser click-through (MT-1) was not executed in a live headless browser in this step; HTTP serving, CSP, JS syntax, and XSS sanitization were verified automatically.

---

### [Phase 1 / T-109 Review Corrections] Asset Loading, Subject Terminology & Browser Visual Review
- **Date:** 2026-12-06
- **Status:** Completed
- **Root Cause (Issue 1 — Unstyled HTML & Stuck Loading on `:5500/frontend/index.html`):**
  - `frontend/index.html` used root-absolute asset URLs (`/css/...`, `/js/router.js`) and `config.js` hardcoded `API_BASE_URL = "/api/v1"`. When opened via VS Code Live Server at `http://127.0.0.1:5500/frontend/index.html`, `/css/*` and `/js/*` resolved to `:5500/css/*` (404) instead of `:5500/frontend/css/*`, leaving unstyled HTML stuck on `"Loading IntelliLearn…"`.
- **Fixes Applied (Verified):**
  - [frontend/index.html](frontend/index.html): switched to relative asset paths (`./css/*.css`, `./js/router.js`) and added `<link rel="icon" href="data:,">` to eliminate `/favicon.ico` 404.
  - [frontend/js/config.js](frontend/js/config.js): kept `API_BASE_URL = "/api/v1"` for FastAPI same-origin (`http://127.0.0.1:8000/`) and added automatic `:8000` targeting when served from port `5500`.
  - [frontend/index.html](frontend/index.html), [frontend/js/pages/courses.js](frontend/js/pages/courses.js), [frontend/js/pages/course-overview.js](frontend/js/pages/course-overview.js): updated user-facing labels from "Courses" / "New course" to "My Subjects" / "Add subject" / "New subject" while preserving `#/courses` routes and `/api/v1/courses` contracts.
  - [backend/tests/api/test_frontend_shell.py](backend/tests/api/test_frontend_shell.py): added assertions for `/css/tokens.css` and `/js/router.js` HTTP 200.
- **Browser Visual Verification (`http://127.0.0.1:8000/`):**
  - Page rendered "My Subjects" with dark theme (`rgb(13, 17, 23)`), styled header, "Student" badge, "Add subject" button, and functional "New subject" modal.
  - 18/19 requests returned HTTP 200 (all 4 CSS files, 11 JS modules, `/api/v1/users/me`, `/api/v1/courses`); the single `/favicon.ico` 404 was subsequently fixed via `<link rel="icon" href="data:,">`. Zero JS runtime errors or CSP violations.
- **Checks & Actual Output:**
  - `node --test frontend/tests/sanitize.test.mjs`: `2 passed, 0 failed`.
  - `ruff check .` & `ruff format --check .` (`78 files`): clean; `mypy` (`53 source files`): clean.
  - `pytest -v`: `52 passed` (verified on final run).

---

### [Phase 1 / Governance] Frontend Design Specification (`docs/DESIGN.md`)
- **Date:** 2026-12-06
- **Status:** Completed (Documentation-only; application code unchanged)
- **Files Created / Modified:**
  - [docs/DESIGN.md](docs/DESIGN.md): Created authoritative 14-section frontend design specification covering hybrid navigation, Paper (Light) and Ink Graphite (Dark) palettes with restrained violet/lavender accents (`#5b46b5` / `#b4a2f8`), WCAG 2.1 contrast ratios (all `>= 4.80:1`), typography, 4 px spacing, component specs, states, accessibility, and anti-patterns.
  - [AGENTS.md](AGENTS.md): Added `docs/DESIGN.md` as authoritative for frontend design and mandated screenshot/visual verification for substantial UI changes.
- **Checks & Actual Output:**
  - Computed WCAG 2.1 contrast ratios via Python script in `.venv` for all Light and Dark text/accent/semantic pairs (all `>= 4.80:1`).
  - Verified no HTML, CSS, JS, or backend application code was modified.

---

### [Phase 1 / Governance] `docs/DESIGN.md` & `AGENTS.md` Final Review Corrections
- **Date:** 2026-12-06
- **Status:** Completed (Documentation-only; application code unchanged)
- **Files Modified:**
  - [docs/DESIGN.md](docs/DESIGN.md):
    - Updated status to `Proposed Design Specification v1.0 — Pending Final Review (6 Dec 2026)`.
    - Clarified `system` theme (`prefers-color-scheme`), explicit `light`/`dark` override, `localStorage` persistence, and pre-paint external `'self'` `<head>` script to avoid flash without violating CSP.
    - Clarified that the global sidebar never displays an unlimited nested topic/material tree (detailed trees live inside `#/courses/:id*`).
    - Documented exact Phase 1 vs. Phase 2–4 support for `CRS-6 /progress` (`topics_total` and `materials_total` live in Phase 1; `materials_ready`, `topics_mastered`, `topics_unassessed`, `overall_percent`, and `tasks_*` depend on Phases 2–4 and must be omitted/hidden until active).
  - [AGENTS.md](AGENTS.md):
    - Fixed broken/imprecise doc references (`docs/00 §5` -> `docs/11_DECISIONS_AND_RISKS.md §3.2`, `docs/09 §6` -> `docs/09_ROADMAP_AND_TASKS.md §2 or §7`, `docs/09 §5` -> `§4`, `docs/02 §4–5` -> `§5–7`).
    - Added mandatory visual verification in both light and dark themes, on desktop and mobile, for substantial frontend changes.
- **Verification:**
  - Checked all `docs/*.md` paths referenced in `AGENTS.md` exist on disk; confirmed zero HTML/CSS/JS/backend files modified.

---

### [Phase 2 / T-201–T-206, T-208] RAG Pipeline, Ingestion, Retrieval & Study Partner (Backend + Frontend)
- **Date:** 2026-12-06
- **Status:** Completed with `FakeLLMProvider` (`T-207` explicitly deferred; real-LLM Gate G2 verification pending Decision **D-01**)
- **Files Created / Modified:**
  - **T-201:** [backend/app/rag/__init__.py](backend/app/rag/__init__.py), [extraction.py](backend/app/rag/extraction.py), [cleaning.py](backend/app/rag/cleaning.py), [backend/tests/fixtures/pdf_factory.py](backend/tests/fixtures/pdf_factory.py), [test_extraction_cleaning.py](backend/tests/unit/test_extraction_cleaning.py), [test_sec3_pdf.py](backend/tests/security/test_sec3_pdf.py).
  - **T-202:** [backend/app/rag/chunking.py](backend/app/rag/chunking.py), [test_chunking.py](backend/tests/unit/test_chunking.py).
  - **T-203:** [backend/app/rag/embedder.py](backend/app/rag/embedder.py), [vector_store.py](backend/app/rag/vector_store.py), [reindex.py](backend/app/rag/reindex.py), [scripts/check_index.py](scripts/check_index.py), [test_embedder_vector_store.py](backend/tests/unit/test_embedder_vector_store.py), [test_reindex_check_index.py](backend/tests/integration/test_reindex_check_index.py).
  - **T-204:** [backend/app/rag/runtime.py](backend/app/rag/runtime.py), [ingestion.py](backend/app/rag/ingestion.py), updated [materials/schemas.py](backend/app/modules/materials/schemas.py), [materials/service.py](backend/app/modules/materials/service.py), [materials/router.py](backend/app/modules/materials/router.py) (`MAT-1` background task, `MAT-5` vector sync, `MAT-6`, `MAT-8`), [courses/service.py](backend/app/modules/courses/service.py), [main.py](backend/app/main.py) (startup sweep, index consistency log, `/health` status), [test_ingestion_workflow.py](backend/tests/integration/test_ingestion_workflow.py).
  - **T-205:** [backend/app/rag/retriever.py](backend/app/rag/retriever.py), [scripts/calibrate_retrieval.py](scripts/calibrate_retrieval.py), [backend/tests/fixtures/gold_qa_example.jsonl](backend/tests/fixtures/gold_qa_example.jsonl), [test_retriever.py](backend/tests/integration/test_retriever.py).
  - **T-206:** [backend/app/ai/validators/__init__.py](backend/app/ai/validators/__init__.py), [answer_validator.py](backend/app/ai/validators/answer_validator.py), [qa_general_v1.md](backend/app/ai/prompts/qa_general_v1.md), [prompts/CHANGELOG.md](backend/app/ai/prompts/CHANGELOG.md), [workflows/__init__.py](backend/app/ai/workflows/__init__.py), [study_partner.py](backend/app/ai/workflows/study_partner.py), [core/security.py](backend/app/core/security.py) (`slowapi` `429` + `Retry-After`), `backend/app/modules/study_partner/{schemas,service,router}.py` (`SP-1..6`), [main.py](backend/app/main.py), [injection_chunks.json](backend/tests/fixtures/injection_chunks.json), [test_answer_validator.py](backend/tests/unit/test_answer_validator.py), [test_study_partner.py](backend/tests/api/test_study_partner.py), [test_sec7_injection_and_ratelimit.py](backend/tests/security/test_sec7_injection_and_ratelimit.py).
  - **T-208:** [frontend/js/api.js](frontend/js/api.js), [router.js](frontend/js/router.js), [pages/course-overview.js](frontend/js/pages/course-overview.js), [pages/materials.js](frontend/js/pages/materials.js) (status polling + modal delete + reprocess), [pages/study-partner.js](frontend/js/pages/study-partner.js) (chat, scope controls, source cards, grounded/ungrounded/not-covered states), [frontend/css/pages.css](frontend/css/pages.css).
- **Problems & Fixes (Verified):**
  1. `make_header_footer_pdf` repeated identical list/code lines across all 4 pages, causing `_detect_repeated_headers_footers` to strip them -> made body list/code items page-specific and wrapped lines within page width.
  2. `render_prompt(...)` returned `(version, system, user)` tuple rather than an object -> unpacked tuple in `StudyPartnerWorkflow`, resolving `DataError` (`prompt_version` > 50 chars) and `mypy` errors.
  3. `test_study_partner_returns_503_when_llm_not_configured` passed raw `str` instead of `SecretStr` to `Settings.model_copy` -> switched to `SecretStr("CHANGE_ME")`.
  4. `test_sec11` rate-limit test hit global `get_settings()` cache -> monkeypatched `app.core.security.get_settings` and reset `limiter` before test.
- **Unresolved / Deferred:**
  - **D-01** (real LLM provider/key/model) remains open; Gate G2 real-LLM verification is pending D-01.
  - **T-207** (`summarize` mode) is explicitly deferred.
  - **G1** remains conditional until live browser walkthrough and remote GitHub Actions CI are executed.

---

### [Post-Phase 2 Diagnostic & Repair] VS Code Pylance Imports & Frontend `Failed to fetch`
- **Date:** 2026-12-06
- **Status:** Completed
- **Issue 1 (`scripts/check_index.py` unresolved imports in VS Code):**
  - **Root Cause:** `scripts/check_index.py` executed cleanly via `.venv\Scripts\python.exe scripts/check_index.py --verbose` (`Index consistency check passed: 0 mismatches.`) because it adds `backend/` to `sys.path` at runtime. However, the workspace had no `.vscode/settings.json`, so VS Code / Pylance did not know to select `.venv\Scripts\python.exe` or include `${workspaceFolder}/backend` in `python.analysis.extraPaths`.
  - **Fix Applied:** Added [.vscode/settings.json](.vscode/settings.json) setting `"python.defaultInterpreterPath": "${workspaceFolder}/.venv/Scripts/python.exe"` and `"python.analysis.extraPaths": ["${workspaceFolder}/backend"]`. No application code hacks were added.
- **Issue 2 (Frontend `Offline` / `Failed to fetch` at `http://127.0.0.1:5500/frontend/index.html`):**
  - **Root Cause:** Port inspection (`Get-NetTCPConnection -LocalPort 8000,5500`) showed Live Server listening on `5500` while port `8000` had **no listener** (FastAPI `uvicorn` was not running). `frontend/js/config.js` correctly targeted `http://127.0.0.1:8000/api/v1` on port `5500`, so `fetch("/api/v1/users/me")` failed with connection refused (`TypeError: Failed to fetch`), causing `router.js` to display `Offline`.
  - **Verification (Live Browser with `uvicorn app.main:app --host 127.0.0.1 --port 8000`):**
    - `GET /api/v1/health`: HTTP 200 (`status: "ok"`, `db: "ok"`, `llm_configured: true`).
    - `GET /api/v1/users/me`: HTTP 200 (`display_name: "Student"`).
    - Live Server (`http://127.0.0.1:5500/frontend/index.html`): Loaded `Student` badge and `My Subjects` with 0 Console errors and `access-control-allow-origin: http://127.0.0.1:5500`.
    - FastAPI-served (`http://127.0.0.1:8000/`): Full navigation walkthrough (`My Subjects` -> create `"Walkthrough OS"` -> `Overview` -> `Materials` -> `Study Partner` empty-materials guard -> delete subject) succeeded with 0 Console errors and 34/34 successful Network requests.
    - **Limitation:** Browser MCP `chrome_devtools:upload_file` denied local file paths (`is not within any of the configured workspace roots`), so live browser PDF file selection/upload could not be triggered via MCP (upload + ingestion + polling remain verified by automated integration/API tests).

---

### [Post-Phase 2 Defect Repair] Study Partner Frontend `doc.createDocumentFragment is not a function`
- **Date:** 2026-12-06
- **Status:** Completed
- **Root Cause:** `renderMarkdownLite(rawText, doc = document)` in [frontend/js/sanitize.js](frontend/js/sanitize.js) takes `(rawText, doc)` and returns a `DocumentFragment`. [frontend/js/pages/study-partner.js](frontend/js/pages/study-partner.js) line 133 called `renderMarkdownLite(bodyEl, msg.content)` with arguments reversed, passing `msg.content` (a `string`) as `doc`, which threw `TypeError: doc.createDocumentFragment is not a function` when rendering any assistant response.
- **Fix Applied:** Updated [frontend/js/pages/study-partner.js](frontend/js/pages/study-partner.js) to `bodyEl.appendChild(renderMarkdownLite(msg.content));`, preserving XSS-safe `DocumentFragment` rendering without `.innerHTML`. Added a regression test in [frontend/tests/sanitize.test.mjs](frontend/tests/sanitize.test.mjs).
- **Live Browser Verification (`http://127.0.0.1:8000/` against existing `Operatin System` / `OS_notes` `65 pages`, `105 chunks`, `ready`):**
  - Unrelated question (`"How do you bake a sourdough loaf?"`): `POST /api/v1/conversations/.../messages` -> HTTP `201`; rendered `Not covered / Ungrounded` badge and insufficient-evidence notice; **0 Console errors**.
  - OS question (`"What is an operating system or deadlock?"` with `FakeLLMProvider`): `POST /api/v1/conversations/.../messages` -> HTTP `201`; rendered assistant message, `Ungrounded` badge, and 3 source cards (`S1` pp. 42–43 @ 65%, `S2` pp. 36–37 @ 65%, `S3` p. 1 @ 63%); **0 Console errors**.

---

### [Post-Phase 2 Assessment] Study Partner Response Quality Review (Read-Only)
- **Date:** 2026-12-06
- **Status:** Completed (no application code modified; D-01 remains open)
- **Findings:**
  - **End-to-end pipeline:** Retrieval (`SentenceTransformerEmbedder` + `FaissVectorStore` + `CourseRetriever`), prompting (`qa_v1`, `explain_v1`, `qa_general_v1`), structured validation (`parse_and_validate`, `validate_qa_output`), persistence (`Message`, `MessageSource`), and frontend rendering (`renderMarkdownLite`, source cards, grounding badges) are all wired and functional.
  - **`Deterministic fake response.`:** Appears because `LLM_PROVIDER=fake` routes to `FakeLLMProvider.generate_structured()`, which returns `{"answer": "Deterministic fake response.", "grounded": false, "used_sources": []}` when unscripted, while real FAISS retrieval still populates `MessageSource` cards.
  - **Provider readiness:** `LLMProvider` (`ai/llm/base.py`) and `StudyPartnerWorkflow` require no architectural changes once D-01 is resolved — only a concrete adapter in `ai/llm/providers/<chosen>.py`, `factory.py` wiring, and `LLM_MAX_RETRIES` retry handling.
  - **Identified gaps for D-01 / T-207:** (1) `qa_v1.md` / `explain_v1.md` should include explicit formatting/example guidance and schema reminders if needed by the chosen provider; (2) `T-207` (`summarize`) remains deferred and requires map-reduce (`<= 8` LLM calls, `{summary, key_points[]}`) per `docs/05` §5.6; (3) `RETRIEVAL_MIN_SCORE=0.30` remains provisional until calibrated with `scripts/calibrate_retrieval.py`.

---

### [Post-Phase 2 / D-01] Provider & Model Evaluation (Proposal — Awaiting Approval)
- **Date:** 2026-12-06
- **Status:** Proposal logged (no provider implemented; no paid/live API calls made)
- **Evaluated Candidates:**
  1. **Groq `openai/gpt-oss-120b` (Recommended Primary):** 131,072-token context; native `response_format: {"type": "json_schema", "json_schema": {"strict": true, ...}}`; `reasoning_effort` (`low`/`medium`/`high`) + `include_reasoning=false`; free tier 10 RPM / 100 RPD / 8,000 TPM / 200,000 TPD; no-training policy with optional Zero Data Retention (ZDR) toggle in Groq Console; paid fallback \$0.33/1M input (\$0.17 cached) and \$0.71/1M output.
  2. **Groq `openai/gpt-oss-20b` (Recommended Fallback):** Same 131k context, native `json_schema`, ZDR/no-training policy, and free-tier limits (10 RPM / 100 RPD / 8,000 TPM / 200,000 TPD), with lower latency and smaller model capacity.
  3. **OpenRouter `nvidia/nemotron-3-ultra-550b-a55b:free` (Not Recommended):** 1M context, 20 RPM / 50 RPD free tier (1,000 RPD after \$10 credit purchase), **no native `json_schema` structured outputs**, and upstream NVIDIA free terms allow logging/training on inputs and outputs (violates student-notes privacy preference in `docs/07` §9). Alternative `openrouter/free` routes dynamically without guaranteed model/privacy consistency.
  4. **Hugging Face Inference Providers (Not Recommended):** \$0 monthly free credits for Free-tier accounts (`402 Payment Required` without prepaid credits or \$9/mo PRO subscription with \$2/mo credits).
- **Context Budget & Parameter Findings:**
  - Groq free tier enforces **8,000 TPM**. IntelliLearn's `RAG_CONTEXT_MAX_WORDS=1800` (~2,400 tokens) + `CHAT_HISTORY_TURNS=4` + system prompt + output (~500–800 tokens) totals ~3,200–4,200 tokens per request, fitting within 8,000 TPM for single requests, though `reasoning_effort="low"` and `include_reasoning=false` should be set so reasoning tokens do not exhaust `LLM_MAX_OUTPUT_TOKENS` (`1500`) or TPM.
- **Evaluation Set Created:** [backend/tests/fixtures/d01_eval_set.jsonl](backend/tests/fixtures/d01_eval_set.jsonl) (9 cases covering factual, conceptual, multi-chunk, deadlock/sync, summarization, explain-with-examples, absent-from-PDF, and prompt injection against `OS_notes`). No live benchmark scores were fabricated.

---

### [Post-Phase 2 / D-01 Approved] `GroqProvider` Implementation & `/health` Fix
- **Date:** 2026-12-06
- **Status:** Completed (mocked HTTP tests passing; opt-in `@pytest.mark.live` smoke test ready)
- **Changes Made:**
  - [backend/app/ai/llm/providers/groq.py](backend/app/ai/llm/providers/groq.py): Implemented `GroqProvider` using `httpx.Client` + `tenacity` (`LLM_MAX_RETRIES`, exponential backoff + jitter on `LLMTimeout`, `LLMRateLimited`, and 5xx/transport errors; immediate failure on non-retryable 4xx / `content_filter`), `normalize_strict_json_schema` (`additionalProperties: false`, all properties in `required`), `reasoning_effort="low"`, `include_reasoning=False` for `openai/gpt-oss-*`, and zero secret/prompt/content logging.
  - [backend/app/ai/llm/factory.py](backend/app/ai/llm/factory.py): Wired `llm_provider == "groq"` to `GroqProvider` while preserving `FakeLLMProvider` for `fake`.
  - [backend/app/core/config.py](backend/app/core/config.py): Added `"groq"` to `llm_provider` `Literal` and updated `Settings.llm_configured` so `fake` returns `False` and `/api/v1/health` distinguishes a real configured provider from `fake`.
  - [.env.example](.env.example), [docs/10_DEV_GUIDE.md](docs/10_DEV_GUIDE.md), [docs/11_DECISIONS_AND_RISKS.md](docs/11_DECISIONS_AND_RISKS.md): Locked D-01 (`groq`, `openai/gpt-oss-120b` primary, `openai/gpt-oss-20b` fallback).
  - [backend/tests/unit/test_groq_provider.py](backend/tests/unit/test_groq_provider.py): Added mocked HTTP tests (`httpx.MockTransport`) + opt-in `@pytest.mark.live` smoke test (`RUN_LIVE_LLM_TESTS=1`).

---

### [Post-Phase 2 Refinement] Study Partner Quality, Grounding & Presentation
- **Date:** 2026-12-06
- **Status:** Completed (`T-207` remains deferred; `docs/DESIGN.md` untouched)
- **Root Causes Identified:**
  1. `qa_v1` / `explain_v1` / `qa_general_v1` did not instruct question-adaptive formatting (comparison tables, headings, bulleted/numbered steps) or strict supporting-only citation discipline.
  2. `CourseRetriever` applied `_DIVERSITY_MAX_PER_MATERIAL = 3` even when a course had only 1 ready material, artificially capping retrieval at 3 chunks instead of `RETRIEVAL_TOP_K` (`6`).
  3. `StudyPartnerWorkflow` did not fall back to `qa_general_v2` when `allow_general_knowledge=True` and non-empty retrieved chunks failed to cover the question (`grounded=False`).
  4. `renderMarkdownLite` lacked headings, ordered lists, blockquotes, Markdown tables, and `[S#]` citation styling; source cards expanded 500-char excerpts by default; `tokens.css` lacked `@media (prefers-color-scheme: light)`.
- **Changes Made:**
  - Backend: [qa_v2.md](backend/app/ai/prompts/qa_v2.md), [explain_v2.md](backend/app/ai/prompts/explain_v2.md), [qa_general_v2.md](backend/app/ai/prompts/qa_general_v2.md), [CHANGELOG.md](backend/app/ai/prompts/CHANGELOG.md), [study_partner.py](backend/app/ai/workflows/study_partner.py), [retriever.py](backend/app/rag/retriever.py).
  - Frontend: [sanitize.js](frontend/js/sanitize.js), [study-partner.js](frontend/js/pages/study-partner.js), [tokens.css](frontend/css/tokens.css), [pages.css](frontend/css/pages.css).
  - Tests & Eval: [d01_eval_set.jsonl](backend/tests/fixtures/d01_eval_set.jsonl), [test_study_partner.py](backend/tests/api/test_study_partner.py), [sanitize.test.mjs](frontend/tests/sanitize.test.mjs).
- **Verification:**
  - Automated: `ruff check .` & `ruff format --check .` (`112 files`), `mypy` (`71 source files`), `pytest -v` (`90 passed, 1 skipped`), `node --test frontend/tests/sanitize.test.mjs` (`4 passed`), `node --check` on all `.js` files.
  - Live Groq smoke (`RUN_LIVE_LLM_TESTS=1 pytest -v -m live`): `1 passed in 1.61s`.
  - Live browser (`http://127.0.0.1:8000/`): Verified Desktop & Mobile in both Light and Dark themes (0 Console errors, 0 failed Network requests, 0 horizontal overflow on `390px`), compact expandable `<details>` cited vs uncited source grouping, and `Not covered / Ungrounded` handling. (Note: the pre-existing `uvicorn` process on port `8000` was not restarted, so its in-memory Python prompts/retriever remained at the prior version while frontend assets loaded fresh from disk.)

---

### [Post-Phase 2 Follow-Up] Comparison Tables, Device-Aware Enter-to-Send & Full E2E Verification
- **Date:** 2026-12-06
- **Status:** Completed (`docs/DESIGN.md` untouched; `T-207` remains deferred)
- **Changes Made:**
  - [backend/app/ai/prompts/qa_v2.md](backend/app/ai/prompts/qa_v2.md), [qa_general_v2.md](backend/app/ai/prompts/qa_general_v2.md): Strengthened comparison-table formatting instructions (4–6 meaningful technical criteria, intro + takeaway, no forced tables for non-comparisons).
  - [backend/app/ai/validators/answer_validator.py](backend/app/ai/validators/answer_validator.py): Added `is_comparison_question`, `has_markdown_table`, and `validate_comparison_table` (enforces Markdown table on grounded / general-knowledge comparison answers while allowing `grounded=False` when evidence is absent).
  - [backend/app/ai/workflows/study_partner.py](backend/app/ai/workflows/study_partner.py): Attached `validate_comparison_table` to `parse_and_validate(..., max_repairs=1)` when `is_comparison_question(req.query)` is True.
  - [frontend/js/pages/study-partner.js](frontend/js/pages/study-partner.js): Added `isTouchPrimaryDevice` (`matchMedia('(pointer: coarse)')`) and `handleComposerKeydown` (Desktop `Enter` submits, `Shift+Enter` inserts newline; Mobile `Enter` does not submit, `Ask` button submits; IME `isComposing`/`229`, empty input, and in-flight submission guards).
  - Tests: [backend/tests/unit/test_answer_validator.py](backend/tests/unit/test_answer_validator.py), [backend/tests/api/test_study_partner.py](backend/tests/api/test_study_partner.py), [frontend/tests/composer_keyboard.test.mjs](frontend/tests/composer_keyboard.test.mjs).
- **Verification (Restarted `uvicorn` PID `475260`, Groq `openai/gpt-oss-120b`):**
  - Automated: `ruff check .` & `ruff format --check .` (`112 files`), `mypy` (`71 source files`), `pytest -v` (`98 passed, 1 skipped`), `node --test` (`11 passed, 0 failed`), `node --check` on all `.js` files.
  - Live Groq (`RUN_LIVE_LLM_TESTS=1 pytest -v -m live`): `1 passed in 2.50s`.
  - Live browser E2E (`http://127.0.0.1:8000/`): Verified Desktop `Shift+Enter` (newline) & `Enter` (submits `201`), Mobile (`390x844`, `pointer: coarse`) `Enter` (newline) & `Ask` button (`201`), `"Compare process and thread."` (6-row `<table>`, 6 retrieved / 3 cited), `"Differentiate starvation and convoy effect."` (5-row `<table>`, 1 cited), `"Explain deadlock."` (4 conditions, 6 retrieved / 2 cited), `"Explain semaphores with an example."` (code block, 6 retrieved / 2 cited), `"Compare FCFS and SJF."` (honest `Ungrounded` when acronyms missed top-6 retrieval), `"What is the TCP three-way handshake?"` (`Not covered / Ungrounded` vs `allow_general_knowledge=True` callout), 0 Console errors, 0 failed Network requests, 0 mobile horizontal overflow.


---

### [Stages B–E] `DESIGN_v2.0.md` Frontend Shell, Hybrid RAG Retrieval, Phase 3–4 MVP & 55-Route Verification
- **Date:** 2026-12-06
- **Status:** Completed (`T-207` summarize and `T-401`–`T-403` ML training remain deferred/gated per D-05)
- **Changes Made:**
  - **Stage B (`DESIGN_v2.0.md` Frontend Shell & Pages):**
    - Added [theme-init.js](frontend/js/theme-init.js), [icons.js](frontend/js/icons.js), [shell.js](frontend/js/shell.js); updated [tokens.css](frontend/css/tokens.css), [base.css](frontend/css/base.css), [components.css](frontend/css/components.css), [pages.css](frontend/css/pages.css), [index.html](frontend/index.html), [router.js](frontend/js/router.js), [modal.js](frontend/js/ui/modal.js), [toast.js](frontend/js/ui/toast.js), and refactored [courses.js](frontend/js/pages/courses.js), [course-overview.js](frontend/js/pages/course-overview.js), [materials.js](frontend/js/pages/materials.js), [study-partner.js](frontend/js/pages/study-partner.js).
    - Fixed `< 1024px` Study Partner responsive sidebar hiding (`.sp-layout .sp-sidebar { display: none; }`) and long conversation title wrapping (`overflow-wrap: anywhere`).
  - **Stage C (Hybrid Dense + Lexical RAG Retrieval):**
    - Updated [backend/app/rag/retriever.py](backend/app/rag/retriever.py) with dependency-free IDF-weighted lexical scoring combined via noisy-OR (`1 - (1 - dense) * (1 - 0.65 * lexical)`); added regression test in [test_retriever.py](backend/tests/integration/test_retriever.py).
    - Measured before/after on `OS_notes.pdf`: `"Compare FCFS and SJF."` improved from `max_score=0.3945` (0 SJF chunks, all pages 56–65) to `max_score=0.6859` (`S1 p.25-25`, `S4 p.26-27`, both `fcfs=True, sjf=True`); `"SJF"` improved from `count=0 (0.1603)` to `count=2 (0.6178)`.
  - **Stage D (Phase 3 & Phase 4 MVP):**
    - **T-301 / T-302:** [quiz_validator.py](backend/app/ai/validators/quiz_validator.py), [quiz_generation.py](backend/app/ai/workflows/quiz_generation.py), `backend/app/modules/quizzes/{schemas,service,router}.py` (`QZ-1..8`), plus deterministic quiz fallback in [fake.py](backend/app/ai/llm/providers/fake.py).
    - **T-303:** [ml/baseline.py](backend/app/ml/baseline.py), [mastery.py](backend/app/ai/workflows/mastery.py), `backend/app/modules/analytics/{schemas,service,router}.py` (`AN-1..5`).
    - **T-404 / T-405 / ML-1..2:** `backend/app/modules/recommendations/{schemas,service,router}.py` (`REC-1..3`), `backend/app/modules/planner/{schemas,scheduler,service,router}.py` (`PLN-1..9`), [ml_registry/router.py](backend/app/modules/ml_registry/router.py), and `GET /api/v1/topics/{topic_id}/prerequisites` (`TOP-6`) in `topics/`.
    - **T-304 / T-406:** [api.js](frontend/js/api.js), [quizzes.js](frontend/js/pages/quizzes.js), [analytics.js](frontend/js/pages/analytics.js) (inline SVG trend & activity charts), [recommendations.js](frontend/js/pages/recommendations.js), [plan.js](frontend/js/pages/plan.js).
  - **Stage E (Hardening & Contract Tests):**
    - Added [test_api_contract.py](backend/tests/api/test_api_contract.py) (verifies all 55 routes in `docs/04_API_SPECIFICATION.md` §6), [test_layering.py](backend/tests/unit/test_layering.py), [test_baseline_mastery.py](backend/tests/unit/test_baseline_mastery.py), [test_quiz_generation.py](backend/tests/unit/test_quiz_generation.py), [test_quizzes_and_analytics.py](backend/tests/integration/test_quizzes_and_analytics.py), and [test_recommendations_and_planner.py](backend/tests/integration/test_recommendations_and_planner.py).
- **Checks & Actual Output:**
  - `pytest -q`: `107 passed, 1 skipped in 54.93s` (1 skipped is `@pytest.mark.live` Groq smoke test).
  - `ruff check app tests`: `All checks passed!`.
  - `mypy app`: `Success: no issues found in 91 source files`.
  - `node --test frontend/tests/*.mjs`: `11 passed, 0 failed`; `node --check` on all `.js` files: exit code `0`.
