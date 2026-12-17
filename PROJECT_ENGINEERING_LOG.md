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

## 2026-12-07 — Phase 0 Functional Debugging, UI/UX Refinement & Release Gate (`intellilearn_functional_debugging_ui`)
- **Scope & Constraints:** Executed Phase 0 audit, Batches 1–5 implementation, live browser verification, and Playwright E2E regression suite in the isolated worktree while preserving the 55-route OpenAPI contract (`test_api_contract.py`), `StudyPlanCreate` schema, and PostgreSQL schema.
- **Key Changes:**
  - **Batch 1 (Shell & Navigation):** Fixed `.status-banner[hidden]`, desktop `.topbar__menu-btn` specificity override, `Escape`/resize drawer cleanup with focus restoration (`shell.js`, `base.css`), and collapsed sidebar `productMark(20)` + `title="IntelliLearn"`.
  - **Batch 2 (Study Partner & Composer):** Redesigned `study-partner.js` & `pages.css` into a compact conversation rail, scrollable message thread, and bottom-anchored bounded composer (`44px–180px`, `resize: none`, internal scroll), preserving `isTouchPrimaryDevice`, `handleComposerKeydown`, and `renderMarkdownLite(msg.content)`.
  - **Batch 3 (Quiz Grounding & Explanation Handoff):** Hardened `quiz_generate_v1.md` and `quiz_generation.py` (sufficiency & content-overlap grounding checks for non-fake providers), added `QuizCreate.material_ids` selector, empty-topic guard, per-question timing, hydrated `Source evidence` via `GET /materials/{id}/chunks`, and `"Explain in Study Partner"` handoff (`quizzes.js`, `study-partner.js`).
  - **Batch 4 (Planner, Recommendations, Analytics & Dashboards):** Upgraded `plan.js` (weekday checkboxes, `Today`/`This Week`/`All Tasks`, overdue badges, task edit/reschedule modal), `recommendations/service.py` + `recommendations.js` (mistake & pending-plan signals, `reason_codes`, `score_components`, Study Partner & Add-to-Plan actions), `analytics.js` (hover/focus/touch `.chart-tooltip`, axis labels/units, metric definitions), and `courses.js` / `course-overview.js` (real-data summaries, shortcuts, topic edit & prerequisites modals), eliminating CSP inline-style violations.
  - **Batch 5 (Test Hygiene & E2E):** Fixed pre-existing `TestClient` `BackgroundTasks` race in `test_ingestion_failure_modes_clean_up_chunks_and_vectors` (`test_ingestion_workflow.py`) and added `frontend/tests/e2e/phase0_regression.spec.mjs`.
- **Verification:**
  - `node --test frontend/tests/composer_keyboard.test.mjs frontend/tests/sanitize.test.mjs`: `11 passed, 0 failed`.
  - `ruff check .` & `ruff format --check .`: `All checks passed!`, `137 files already formatted`.
  - `mypy app`: `Success: no issues found in 91 source files`.
  - `pytest -q --tb=short` (dev server stopped): `108 passed, 1 skipped in 45.70s`.
  - `npx playwright test` (`LLM_PROVIDER=fake`, `1280×800`, `768×1024`, `390×844`, Paper Light & Graphite Dark): `1 passed (44.8s)`, `0` console errors, `0` failed requests.
- **Release Gate Verdict:** **READY FOR LOCAL MVP TESTING**; **NOT READY** for external multi-user testing (requires future `AUTH_MODE=jwt` & per-user Groq quota phase).

## 2026-12-07 — Phases 1–10 Completion (`intellilearn_functional_debugging_ui`)
- Completed full Phases 0–10 polish, accessibility (`modal.js` `Tab` focus trap, `44px` coarse/mobile touch targets), Study Plan session/minute & topic-revision enhancements, Recommendations `Learn prerequisite` action, Analytics `Topic Accuracy vs. Mastery` table, and 5-spec Playwright E2E suite across `1440×900`, `1366×768`, `1280×800`, `768×1024`, `390×844` in Paper Light & Graphite Dark themes.
- Final Quality Gate: `node --test` (`11/11`), `ruff check` & `ruff format --check` (`137` files), `mypy app` (`91` files), `pytest` (`108 passed, 1 skipped` in `43.82s`), `npx playwright test` (`5 passed in 1.2m`).
- Created `docs/MASTER_EXECUTION_TRACKER.md`, `docs/PHASE_{0..10}_*.md`, and `docs/FINAL_ENGINEERING_REPORT.md`.

## 2026-12-07 — Independent Acceptance Review (`intellilearn_functional_debugging_ui`)
- **Finding & Fix:** Discovered `StudyPlanCreate.topic_ids` already existed in `backend/app/modules/planner/schemas.py:20` despite Phase 4 report stating it was deferred; exposed `"Topics to include"` checkboxes in `frontend/js/pages/plan.js` and verified in `04_planner_recommendations_analytics.spec.mjs` (zero API/schema changes).
- **Truthful Status Calibration:** Updated `docs/MASTER_EXECUTION_TRACKER.md` and created `docs/REQUIREMENT_ACCEPTANCE_MATRIX.md` & `docs/INDEPENDENT_ACCEPTANCE_REPORT.md` marking Phase 3 (`WAIVED` quiz reporting), Phase 4 (`PARTIAL`: missing topic priority weights/difficulty/`exam_date`), Phase 8 (`PARTIAL`: manual-only contrast/screen-reader), and Phase 9 (`PARTIAL`: no pre-implementation baseline screenshots) honestly.
- **Re-verified After Final Edit:** `node --check` (all `.js`), `node --test` (`11/11`), `ruff check` & `ruff format --check` (`137` files), `mypy app` (`91` files), `pytest -q --tb=short` (`108 passed, 1 skipped` in `44.63s`), `npx playwright test` (`5 passed` in `1.0m`).

## 2026-12-07 — Final Pre-Merge Completion Pass (`intellilearn_functional_debugging_ui`)
- **Study Plan Completion:** Added `topic_priorities`, `topic_difficulties`, and `exam_date` to `StudyPlanCreate` (`backend/app/modules/planner/schemas.py`), updated `scheduler.py` (`build_schedule` priority/difficulty/pre-exam revision) and `service.py` (persisted in `StudyPlan.params` JSONB + `adjust_study_plan`), documented in `docs/04_API_SPECIFICATION.md`, exposed controls + validation in `frontend/js/pages/plan.js`, and added `test_study_plan_priorities_difficulties_and_exam_date` in `tests/integration/test_recommendations_and_planner.py`.
- **Automated `axe-core` Accessibility Audit:** Installed `@axe-core/playwright` (`frontend/package.json`) and created `frontend/tests/e2e/06_accessibility_axe.spec.mjs`. Fixed 3 `axe-core` findings (`label-content-name-mismatch` on `.sidebar__subject-link`, `aria-progressbar-name` on `.mastery-bar`, `nested-interactive` on SVG charts using `role="group"`).
- **Final Verification:** `node --check` (exit 0), `node --test` (`11/11`), `ruff check` & `ruff format --check` (`137` files), `mypy app` (`91` files), `pytest -q --tb=short` (`109 passed, 1 skipped` in `44.15s`), `npx playwright test` (`6 passed` in `1.5m`).

## 2026-12-08 — Final UX Repair & Functional Refinement (`intellilearn_functional_debugging_ui`)
- **Course Filter & Collapsed Sidebar:** Fixed `#subjects-filter` `220px` height bug by removing `analytics-section` from `.subjects-toolbar` (`courses.js`) and enforcing `flex-direction: row` + `height: auto` (`pages.css`). Redesigned collapsed desktop sidebar header (`base.css`) so only the clean IntelliLearn logo shows at rest and **Expand sidebar** appears on hover/focus.
- **Study Plan Scheduler & Timetable:** Fixed chronological spread and deduplication in `build_schedule` (`scheduler.py`) and `adjust_study_plan` (`planner/service.py`); added 4-metric summary strip, date-grouped `All Tasks`, and duplicate-revision guard (`plan.js`, `pages.css`).
- **Recommendations:** Added `accuracy`, `attempts_count`, and `ready_materials` to `score_components`, honest insufficient-data messaging (`recommendations/service.py`), suppressed misleading unassessed `Weakness 50%` + added duplicate-task guard (`recommendations.js`), and deduplicated `Recommended Next Actions` (`courses.js`).
- **Quiz Layout & Generation Quality:** Fixed `<legend>` border-straddling & long-text wrapping (`pages.css`), wired `allow_general_knowledge: bool = False` end-to-end (`quizzes/schemas.py`, `quizzes/service.py`, `quiz_generation.py`, `quiz_generate_v1.md`, `quizzes.js` `#qz-general-knowledge`), and added difficulty calibration + strict grounding checks.
- **Verification:** `node --check` (0), `node --test` (`11/11`), `ruff check` & `ruff format --check` (`138` files), `mypy app` (`91` files), `pytest -q` (`111 passed, 1 skipped`), `npx playwright test` (`6/6`), and live browser verification across `1440×900`, `768×1024`, `390×844` in both themes. See `docs/FINAL_UX_REPAIR_REPORT.md`.


## 2026-12-08 — Multi-User Product Evolution (Stages 0–9) (`intellilearn_functional_debugging_ui`)
- **Scope:** Evolved IntelliLearn from local single-user MVP into a multi-user AI-powered learning platform with email authentication, intelligent PDF topic classification, adaptive 3-phase recommendations, and a unified cross-subject global study timetable.
- **Key Changes:**
  - **Stage 1 (Auth & DB):** Added `argon2-cffi==25.1.0` and `pyjwt==2.15.1` (`backend/requirements.txt`), email delivery abstraction (`backend/app/core/email.py`), `email_verified`/`verified_at` on `User` + `RefreshToken` (rotation & theft detection) + `AuthToken` (`0002_multi_user_auth.py`), `/api/v1/auth/*` + `PATCH /users/me` (`users/{models,schemas,service,router}.py`), `core/security.py`, and SPA auth views + in-memory JWT + silent refresh (`frontend/js/{state,api,router,shell}.js`, `frontend/js/pages/auth.js`).
  - **Stage 2 (Topic Intelligence):** Added topic intelligence columns, `DocumentChunk.topic_id`, `Material.classification_summary`, and `classifying` stage (`0003_topic_intelligence.py`), `app/rag/topic_classifier.py` (structure/heading extraction, LLM + deterministic fallback, never silent `"General"`, duplicate detection, Channel A material exam evidence), `app/rag/exam_evidence.py` (Channel B external web search with explicit offline fallback), `POST /topics/{id}/merge`, `POST /courses/{id}/topics/exam-evidence`, and Topic Intelligence UI (`course-overview.js`).
  - **Stage 3 (Adaptive Recommendations):** Evolved `recommendations/{schemas,service}.py` & `recommendations.js` to 3-phase adaptive progression (Phase A accessible starting topics, Phase B multi-signal evidence, Phase C progressive difficulty & mastered-topic suppression) with human-readable categories, priority labels, prerequisites/unlocks, and traceable evidence.
  - **Stage 4 (Global Planner & Availability):** Added `user_planner_preferences`, `user_availability_rules`, `user_availability_exceptions`, `global_study_sessions` (`0004_global_planner_availability.py`), `planner/{global_scheduler,global_schemas,global_service,global_router}.py`, and `frontend/js/pages/timetable.js` (`#/timetable`) with hybrid availability, non-overlapping cross-subject scheduling, impossible-constraint reporting, and previewable "Adjust from today".
  - **Stage 5–8 (Integration, UI/UX, Security, E2E):** Connected unified `topic_id` and `GlobalStudySession` events across the learning loop, enhanced dashboard today/exam summary (`courses.js`), verified cross-user isolation (`404`) across all new endpoints, and ran two-account JWT E2E + 7-spec Playwright suite.
- **Verification:**
  - `alembic downgrade base` -> `upgrade head` -> `alembic check` (`0004_global_planner_availability (head)`): clean.
  - `ruff check .` & `ruff format --check .` (`156` files): clean.
  - `mypy app` (`98` source files): `Success: no issues found`.
  - `pytest -q --tb=short`: `122 passed, 1 skipped` (1 skipped is opt-in `@pytest.mark.live`).
  - `node --check` (all `.js`) & `node --test`: `11 passed, 0 failed`.
  - `npx playwright test`: 7 specs (including `axe-core` WCAG 2.1 AA, reduced motion, and multi-viewport checks).
- **Status:** **APPROVED FOR HUMAN ACCEPTANCE TESTING** (local verification complete; production deployment requires configuring `.env` with `ENVIRONMENT=production`, `AUTH_MODE=jwt`, strong `JWT_SECRET_KEY`, `COOKIE_SECURE=true`, SMTP credentials, and `LLM_PROVIDER=groq`).

## 2026-12-13 — Auth Screen Shell Hiding, Fail-Closed Login Redirect & Local Dev Outbox Fix
- **Problems Reported & Root Causes Found:**
  1. **Sidebar & topbar visible on `#/login`:** `frontend/css/pages.css` targeted `.app-shell.is-auth-screen`, whereas `frontend/index.html` uses `<div class="shell" id="app-shell">`. Additionally, `#app-sidebar` and `#app-topbar` were not hidden/cleared when entering auth routes.
  2. **Root `/` redirected to dashboard instead of `#/login` & `"Failed to fetch"` errors:** `frontend/js/state.js` defaulted `authMode` to `"single_user"`, and `frontend/js/router.js::loadInitialSession()` silently fell back to `"single_user"` when `/api/v1/auth/mode` failed (e.g., when VS Code Live Server on `:5500` targeted `:8000` with no backend listening, or when `credentials: "include"` conflicted with `single_user` CORS).
  3. **Local manual email verification gap:** Without SMTP configured, `_DEV_OUTBOX` existed only in Python memory, giving manual browser testers no way to retrieve verification or password-reset tokens.
- **Verified Fixes:**
  - [frontend/css/pages.css](frontend/css/pages.css): Fixed selectors to `.shell.is-auth-screen` / `#app-shell.is-auth-screen` so `.sidebar`, `.topbar`, `.shell-backdrop`, and `.status-banner` are hidden (`display: none !important`) and the auth card is centered full-width.
  - [frontend/index.html](frontend/index.html), [frontend/js/pages/auth.js](frontend/js/pages/auth.js), [frontend/js/shell.js](frontend/js/shell.js): Start `#app-shell` in `is-auth-screen` with `#app-sidebar`/`#app-topbar` hidden by default; clear and hide shell chrome in `renderAuthShell()`; restore them in `renderShell()`; add actionable `"Verify now"` / `"Enter verification token"` links on auth forms.
  - [frontend/js/state.js](frontend/js/state.js), [frontend/js/router.js](frontend/js/router.js), [frontend/js/api.js](frontend/js/api.js): Default `authMode` to `"jwt"` (fail-closed), redirect unauthenticated `/` directly to `#/login`, redirect authenticated users away from `#/login`/`#/register`, select `credentials: "same-origin"` for `/auth/mode` and `single_user` requests, and convert `fetch` `TypeError` into a clear `network_error` showing the target `API_BASE_URL`.
  - [backend/app/core/email.py](backend/app/core/email.py): In non-production without SMTP, mirror captured dev/test emails to gitignored `data/tmp/dev_outbox.txt` (never in production, API responses, or logs).
- **Verification & Actual Output:**
  - `node --check` (all `frontend/js/**/*.js`) + `node --test frontend/tests/*.test.mjs`: `11 passed, 0 failed`.
  - `ruff check .` (clean), `ruff format --check .` (`156 files already formatted`), `mypy app` (`0 issues` in 98 files).
  - `pytest -q --tb=short tests/api/test_auth.py tests/api/test_frontend_shell.py tests/security/test_sec1_isolation.py tests/security/test_sec5_security.py`: `8 passed in 41.14s`.
  - `npx playwright test tests/e2e/01_navigation_shell.spec.mjs`: `1 passed`.
  - Live Chrome verification against `http://127.0.0.1:8000/` (`ENVIRONMENT=test`, `AUTH_MODE=jwt`, `intellilearn_test`) and Live Server `http://127.0.0.1:5500/frontend/index.html`: root redirects to `#/login`, sidebar & topbar completely hidden (`display: none`, `hidden=true`), registration + login + sign-out succeed with 0 JS/CORS/fetch errors, and dev verification email recorded in `data/tmp/dev_outbox.txt`.
- **Technical Debt / Reuse Notes:** Reused existing `renderAuthShell`, `renderShell`, and `_DEV_OUTBOX`; no new dependencies added.

## 2026-12-16 — Controlled Refinement Stage 1: Multi-User Data Isolation (`intellilearn_functional_debugging_ui`)
- **Baseline Recorded:** `alembic current` at `0004_global_planner_availability (head)`, `ruff check .` clean, `node --test` `11/11`, baseline `pytest` `116 passed, 6 failed, 1 skipped` (4 dirty `intellilearn_test` state failures, 1 hardcoded past date `2026-12-08` in `test_sec1_isolation.py`, 1 un-filtered course session in `test_learning_loop_e2e.py`).
- **Root Causes Found:**
  1. `Settings.auth_mode` and `.env.example` defaulted to `single_user`, while `users/router.py` still allowed `/auth/register` & `/auth/login` and `get_current_user()` ignored Bearer tokens in `single_user` mode — causing separate accounts to read/write `student@intellilearn.local`.
  2. Cross-account nested ID leaks: `topics/service.py::set_prerequisites` returned `422` instead of `404` on foreign topic IDs; `materials/service.py::update_material` returned `422` on foreign topic IDs; `planner/service.py::add_manual_task` did not validate `material_id` ownership; `courses/service.py::get_owned_course` checked `Enrollment` without `Course.owner_id == user.id`; `global_service.py` and `analytics/service.py` lacked `404` checks on optional `course_id`/`topic_id` filters.
  3. Frontend: `materials.js` `<a href>` PDF download omitted `Authorization: Bearer`; `shell.js` sign-out did not clear `currentCourse` or `sessionStorage`; `router.js` performed an unauthenticated `/auth/refresh` on initial `#/login` load causing a `401` console error.
- **Fixes Applied:**
  - `backend/app/core/config.py`, `.env.example`, `backend/tests/conftest.py`: Defaulted `auth_mode="jwt"` while keeping `test_settings` explicit `single_user` for legacy single-user unit tests.
  - `backend/app/core/security.py`, `backend/app/modules/users/{router,service}.py`: Blocked `/auth/*` (`409`) and Bearer tokens (`401`) when `auth_mode == "single_user"`; verified email confirmation check on refresh.
  - `backend/app/modules/{courses,topics,materials,planner,analytics}/*`: Enforced `Course.owner_id == user.id` and `404` across all nested resource references.
  - `frontend/js/{state,api,shell,router}.js`, `frontend/js/pages/{auth,materials}.js`: Added `clearSessionState()`, `hasSessionHint()`, authenticated Blob PDF downloads, and `single_user` auth-route redirect.
  - `backend/tests/security/test_sec1_isolation.py`, `backend/tests/integration/test_learning_loop_e2e.py`, `backend/tests/integration/test_global_planner.py`, `frontend/tests/e2e/08_two_account_isolation.spec.mjs`, `frontend/playwright*.config.mjs`: Added mandatory `alice.sec@intellilearn.test` & `bob.sec@intellilearn.test` API + browser tests and fixed date/DB hygiene issues.
- **Verification & Output:** `ruff check/format` (151 files clean), `mypy app` (98 files clean), `pytest -q --tb=short` (`124 passed, 1 skipped`), `node --check` & `node --test` (`11/11`), `npx playwright test --config=playwright.jwt.config.mjs` (`1 passed`, 0 console/network errors).
- **Reuse / Refactoring:** Reused `get_owned_course`, centralized `clearSessionState()`, and `_require_jwt_mode` without adding new dependencies.

## 2026-12-16 — Controlled Refinement Stage 2: Eliminate Generic "General" Topic Fallback (`intellilearn_functional_debugging_ui`)
- **Root Causes Found:**
  1. `courses/service.py::create_course` seeded `Topic(title="General", is_default=True)`, and `materials.js` defaulted uploads to `General`, while `topics`, `analytics`, `planner`, `study-partner`, and `quizzes` displayed unused placeholder `General` alongside extracted topics.
  2. Multi-topic PDFs stored only one `Material.topic_id`, while `CourseRetriever`, `quizzes/service.py`, `quiz_generation.py`, `recommendations/service.py`, `planner/service.py`, and `quizzes.js` checked only `Material.topic_id`—leaving secondary topics from the same PDF appearing to have "no ready materials" or 0 chunks.
  3. `topic_classifier.py::_looks_like_heading` missed 1-word headings, `Unit I:` prefixes, trailing colons, and mixed-case titles with minor prepositions; `_derive_fallback_title` generated arbitrary sentence snippets instead of flagging ambiguous documents for review; `materials.js` lacked a "Review & assign topic" flow with extracted excerpts.
- **Fixes Applied:**
  - `backend/app/rag/topic_classifier.py`, `backend/app/rag/ingestion.py`: Improved heading extraction, returned `[]` for sparse/unclassifiable text with explicit `classification_summary` (`needs_review` + `reason`), recorded `topic_ids`/`topic_titles` in `classification_summary`, and added `reclassify_general_materials(...)` preserving IDs and history.
  - `backend/app/rag/retriever.py`, `backend/app/ai/workflows/quiz_generation.py`, `backend/app/modules/{topics,materials,quizzes,analytics,planner,recommendations}/*`: Scoped queries via `DocumentChunk.topic_id`, `Topic.source_pages`, and `Material.classification_summary`, added `TopicOut.has_ready_content` + `include_default` query option, filtered unused placeholder `General` in Analytics/Planner/Recommendations/Topics, and synced chunk topics on manual `PATCH /materials/{id}`.
  - `frontend/js/shell.js`, `frontend/js/pages/{materials,course-overview,study-partner,quizzes,plan,timetable}.js`: Added shared `filterDisplayTopics(...)`, defaulted uploads to `"Auto-detect topics from PDF"`, added `"Review & assign topic"` modal showing extracted text + existing/new topic assignment, and enabled multi-topic PDFs in Quizzes/Study Partner.
- **Verification:** `ruff check/format` (151 files clean), `mypy app` (98 files clean), `pytest` (`7 passed` on `test_topic_classification.py` + `test_topic_intelligence.py`, `15 passed` across Stage 2 suite), `node --check` & `node --test` (`11/11`).


## 2026-12-16 — Controlled Refinement Stage 3: Actionable Adaptive Recommendations (`intellilearn_functional_debugging_ui`)
- **Root Causes Found:**
  1. `recommendations/service.py` emitted technical rationale strings (`"Deterministic rule-based & statistical baseline priorities"`, `"Phase A/B/C"`, `"{score:.2f} decay={...}"`) instead of student-friendly reasons, next actions, and explicit categories (`Start here`, `Strengthen fundamentals`, `Practice`, `Learn next`, `Revise`, `Challenge yourself`, `Exam preparation`).
  2. Dependent topics with unmet prerequisites were scored without hard Phase A gating, allowing advanced topics to appear before foundations, and Study Partner questions risked reading as weakness without neutral phrasing.
  3. Exam relevance evidence combined uploaded-material cues and web research into a single ambiguous summary, and `recommendations.js` required clicking Generate manually on initial load and did not expose an explicit external web exam evidence action.
- **Fixes Applied:**
  - `backend/app/modules/recommendations/{schemas,service}.py`: Added `material_exam_evidence` and `external_exam_evidence` dicts on `RecommendationOut`; replaced technical jargon with student-friendly explanations, actionable next steps, time/difficulty/prerequisite badges, neutral Study Partner signal tracking (`"Questions asked in Study Partner (exploration — not graded as weakness)"`), and `blocked_by_prereq` gating so dependent unassessed topics wait for foundations.
  - `frontend/js/pages/recommendations.js`: Updated UI copy (no technical solver jargon), auto-generated initial recommendations when topics exist, mapped numeric complexity to difficulty labels, and added separated Uploaded-Material Evidence vs External Web Research Evidence display + explicit `"Check web exam evidence"` action.
  - `backend/tests/integration/test_adaptive_recommendations.py`: Verified Phase A prerequisite exclusion, jargon-free explanations, separated exam evidence payloads, and neutral Study Partner signals.
- **Verification & Output:** `ruff check app tests` & `ruff format --check app tests` (`151` files clean), `mypy app` (`98` source files clean), `pytest -v --tb=short tests/integration/test_adaptive_recommendations.py tests/integration/test_recommendations_and_planner.py tests/integration/test_learning_loop_e2e.py` (`4 passed`), `node --check js/pages/recommendations.js`, `node --test` (`11/11`).


## 2026-12-16 — Controlled Refinement Stage 4: Unified Study Planner & Calendar (`intellilearn_functional_debugging_ui`)
- **Root Causes Found:**
  1. Subject Study Plan (`frontend/js/pages/plan.js`) read/wrote legacy `StudyPlan`/`StudyTask` tables while Global Timetable (`timetable.js`) read/wrote `GlobalStudySession`, causing duplicate scheduling systems, mismatched UIs, and `recommendations.js` / `course-overview.js` / `courses.js` still reading legacy `StudyPlan`.
  2. `timetable.js` only displayed `"Today"`, `"Next 7 Days"`, and `"All Sessions"` lists rather than a true calendar with Day, 7-day Monday–Sunday Week, and Month views, previous/next date navigation, explicit Mon–Sat rest-day messaging, leap-year handling, or availability-change rescheduling previews.
  3. `global_scheduler.py` did not subtract completed session minutes per topic or enforce strict chronological prerequisite slot ordering, and `adjust_global_timetable_from_today` deleted future `skipped` sessions and ignored browser-local `start_date`.
- **Fixes Applied:**
  - `backend/app/modules/planner/{global_schemas,global_scheduler,global_service}.py`: Subtracted completed session durations per topic, skipped already-mastered topics unless near an upcoming exam, enforced chronological prerequisite ordering across dates, preserved `skipped` sessions during `adjust_global_timetable_from_today`, added optional timezone-safe `start_date` (`±1` day), and allowed updating `session_type` on session edits.
  - `frontend/js/ui/planner-calendar.js`, `frontend/js/pages/{timetable,plan,recommendations,course-overview,courses}.js`, `frontend/js/shell.js`, `frontend/css/pages.css`: Created shared calendar/planner engine (`renderUnifiedPlannerView`, `openAvailabilityModal`, `openAdjustPreviewModal`, `findNextFreeGlobalSlot`) driving both `#/timetable` and `#/courses/:id/plan` (subject-filtered view) from `GlobalStudySession`; added Day, 7-day Mon–Sun Week (with explicit Mon–Sat notice), and Month grid views with leap-year boundaries, prev/today/next navigation, subject/type/status filters, conflict detection, previewable rescheduling after availability updates, global schedule context in New Subject modal, and `Add to Study Plan` scheduling directly into free global slots.
  - `frontend/tests/planner_calendar.test.mjs`, `backend/tests/integration/test_global_planner.py`, `frontend/tests/e2e/{helpers.mjs,04_planner_recommendations_analytics.spec.mjs,07_global_timetable_and_evolution.spec.mjs}`: Added calendar/leap-year/conflict/slot tests, prerequisite & completed/skipped adjust assertions, idempotent E2E cleanup helper, and unified planner Playwright tests.
- **Verification & Output:** `ruff check/format` (`151` files clean), `mypy app` (`98` source files clean), `pytest` (`6 passed in 9.80s` across `test_global_planner`, `test_recommendations_and_planner`, `test_learning_loop_e2e`, `test_two_account_e2e`, `test_api_contract`), `node --test` (`17/17`), Playwright (`2 passed in 24.2s` for `04` and `07`).


## 2026-12-16 — Controlled Refinement Stage 5: Dashboard & UX Refinement (`intellilearn_functional_debugging_ui`)
- **Fixes Applied:**
  - `frontend/js/pages/courses.js`: Reorganized the Dashboard around `"What should I do today?"` with today's study progress bar (`todayDone/todayTotal` sessions & minutes), Mon–Sun weekly progress badge, Next Scheduled Session action card (with inline completion & calendar link), top Recommended Next Action card, Needs Attention cards (Overdue Sessions, Upcoming Exams with countdown days, Weak Topics needing revision), Upcoming Study Sessions, and compact summary metrics below the primary workflow.
  - `frontend/js/shell.js`: Added accessible account/profile trigger in topbar (`topbar__account-btn`) and sidebar footer (`sidebar__prefs-btn`) displaying avatar initials, `display_name`, and email, a unified Account & Preferences popover with theme selector, workspace-mode-accurate `Account & Privacy` dialog, and Sign out button while keeping `.sidebar__signout-btn` and keeping auth routes free of authenticated chrome.
  - `frontend/js/ui/planner-calendar.js`, `frontend/css/pages.css`: Replaced undefined `var(--border)` with `var(--border-hairline)` on auth styles, added Stage 5 dashboard/account styles, fixed `aria-required-children`/`aria-required-parent` on calendar containers (`role="region"`), and aligned `Previous` / `Next` accessible labels for WCAG 2.5.3 `label-content-name-mismatch`.
- **Verification & Output:** `node --check` cleanly checked `shell.js` & `courses.js`, `node --test` (`17/17`), Playwright (`01_navigation_shell`, `04_planner_recommendations_analytics`, `05_responsive_all_viewports`, `06_accessibility_axe` in Paper Light & Graphite Dark across 7 pages, `07_global_timetable_and_evolution`) all passed with 0 console errors, 0 failed requests, and 0 critical/serious `axe-core` violations.


## 2026-12-16 — Controlled Refinement Stage 6: Final Security & Product Acceptance (`intellilearn_functional_debugging_ui`)
- **Final Stage 6 Fixes Applied:**
  - `backend/app/rag/ingestion.py`: When a user explicitly uploads a PDF to a manual non-default topic (`not current_topic.is_default`), preserved document provenance in `current_topic.source_pages` so quizzes and retrieval on that explicit topic see the uploaded material while keeping Auto-detect multi-topic chunk isolation intact.
  - `backend/tests/security/test_sec1_isolation.py`: Added transactional pre-cleanup of synthetic `alice.sec@intellilearn.test` & `bob.sec@intellilearn.test` inside `db_tx` so API isolation tests remain deterministic after running Playwright JWT tests.
  - `frontend/js/shell.js`: Passed `sectionLabel || "My subjects"` to topbar breadcrumb for non-course routes (shows `Global Timetable` cleanly on `#/timetable`).
  - `docs/MANUAL_SECURITY_TESTING_GUIDE.md`, `frontend/tests/e2e/05_responsive_all_viewports.spec.mjs`, `backend/tests/TRACEABILITY.md`: Updated security guide (`B-1`, `G-1`, `G-2`), added Global Timetable screenshot & overflow coverage across `1440x900`, `1366x768`, `768x1024`, and `390x844` in both Paper Light & Graphite Dark, and recorded Stage 1–6 traceability rows.
- **Complete Final Verification Gate (after last edit):**
  - `alembic check`: `No new upgrade operations detected.` (`0004_global_planner_availability (head)`).
  - `ruff check app tests` & `ruff format --check app tests`: `All checks passed!` (`151 files already formatted`).
  - `mypy app`: `Success: no issues found in 98 source files`.
  - `pytest -q --tb=short`: `126 passed, 1 skipped in 63.92s` (single skip is opt-in `@pytest.mark.live` Groq check).
  - `node --check` (all `frontend/js/**/*.js`): clean; `node --test`: `17 passed, 0 failed`.
  - `npx playwright test --reporter=list`: `7 passed (1.0m)` (`01_navigation_shell`, `02_study_partner_and_materials`, `03_quizzes_and_explanation`, `04_planner_recommendations_analytics`, `05_responsive_all_viewports`, `06_accessibility_axe`, `07_global_timetable_and_evolution`).
  - `npx playwright test --config=playwright.jwt.config.mjs --reporter=list`: `1 passed (13.4s)` (`08_two_account_isolation`).
- **Known Limitations:**
  - Live external Groq LLM calls (`@pytest.mark.live`) and SMTP email delivery were verified with fake/dev providers (`FakeLLMProvider`, `dev_outbox.txt`) in this offline/test environment; production rollout requires valid `.env` settings (`ENVIRONMENT=production`, `AUTH_MODE=jwt`, strong `JWT_SECRET_KEY`, `COOKIE_SECURE=true`, SMTP credentials, and `LLM_PROVIDER=groq`).
- **Final Acceptance Status:** **APPROVED FOR HUMAN ACCEPTANCE TESTING**

---
## Targeted UX & Authentication Fixes (Issues 1–5) — Verification & Stabilization
- **Date:** 2026-12-16
- **Branch / Worktree:** `intellilearn_functional_debugging_ui` (`C:\Users\hp\.gemini\antigravity\worktrees\IntelliLearn\intellilearn_functional_debugging_ui`)
- **Summary of Fixes:**
  1. **Issue 1 (Weekly Timetable Session Cards):** Added `abbreviateSubject()`, `{ compact: true }` single primary action + `<details class="session-context-menu">` `•••` menu, compact Week tile CSS, status styling, and responsive Mon–Sun scroll/jumper layout (`planner-calendar.js`, `pages.css`, `04_planner_recommendations_analytics.spec.mjs`).
  2. **Issue 2 (Analytics & Topic Mastery):** Added `summarizeAndSelectWeakestTopics(topics, limit = 5)` and `summarizeTrend(points)`, replaced duplicated table/list with 4 summary KPIs, prominent top-5 weakest/revision topics, collapsed `"View all topics"` disclosure, and trend badge (`analytics.js`, `analytics_summary.test.mjs`).
  3. **Issue 3 (Email Verification):** Added `is_local_outbox_active()`, `list_dev_outbox_items()`, `email_delivery_mode` in `AuthModeOut`/`RegisterOut`, non-production `/api/v1/auth/dev-outbox` (`404` when `environment == "production"`, `smtp_host` set, or non-JWT), `smtplib.SMTPException`/`OSError` -> `503 email_delivery_failed` preserving unverified accounts, auto-verify `?token=` handling, and clear local-outbox UI panel (`email.py`, `users/*`, `api.js`, `auth.js`, `pages.css`, `test_auth.py`).
  4. **Issue 4 (Sign Out Accessibility):** Added prominent `.account-menu__signout-btn` at the top of `#prefs-popover`, `▾` trigger affordance, `async signOutCurrentSession()` clearing shell/state/cookie + `window.location.replace("#/login")`, and `pageshow` BFCache cleanup (`shell.js`, `router.js`, `pages.css`, `08_two_account_isolation.spec.mjs`).
  5. **Issue 5 (Auth-First `index.html`):** Replaced generic `Loading IntelliLearn…` shell with centered auth-card `Checking session…`, `#/login` default, `setPostLoginRedirect`/`consumePostLoginRedirect` deep-link restore, public `#/register` & `#/verify-email`, and mid-session `401` refresh failure redirect (`index.html`, `state.js`, `router.js`, `api.js`, `auth.js`, `08_two_account_isolation.spec.mjs`).
  6. **Seeded Test-DB Compatibility Fixes:** Scoped user/course/cascade assertions in `test_study_partner.py`, `test_courses_topics.py`, `test_health.py`, and `test_db_constraints.py` so pre-existing UAT rows in `intellilearn_test` coexist cleanly with the automated test suite.
- **Verification Executed (after final edit):**
  - `alembic check`: clean (`No new upgrade operations detected.`)
  - `ruff check app tests` & `ruff format --check app tests`: passed (`151 files already formatted`)
  - `mypy app`: passed (`Success: no issues found in 98 source files`)
  - `pytest -q --tb=short`: `127 passed, 1 skipped in 73.52s`
  - `node --check` on all JS files under `frontend/js`: passed
  - `node --test tests\composer_keyboard.test.mjs tests\sanitize.test.mjs tests\planner_calendar.test.mjs tests\analytics_summary.test.mjs`: `19 passed, 0 failed`
  - Playwright standard (`npx playwright test --reporter=list`): `7 passed` (`01`–`07`)
  - Playwright JWT (`npx playwright test --config=playwright.jwt.config.mjs --reporter=list`): `2 passed` (`08_two_account_isolation.spec.mjs`)
- **Known Environment Limitation (Separate from Code Defects):** `ENVIRONMENT=test` has no `SMTP_HOST` credentials configured, so outgoing verification messages use the local development outbox (`data/tmp/dev_outbox.txt` and `GET /api/v1/auth/dev-outbox`). Production SMTP delivery activates with real SMTP settings; development inspection remains strictly blocked (`404`) in production.

---
## Final UX Consistency, Authentication Routing & Release Readiness Pass
- **Date:** 2026-12-16
- **Branch / Worktree:** `intellilearn_functional_debugging_ui` (`C:\Users\hp\.gemini\antigravity\worktrees\IntelliLearn\intellilearn_functional_debugging_ui`)
- **Supported Runtime Configuration:** FastAPI on `http://127.0.0.1:8010/` (`SERVE_FRONTEND=true`, `AUTH_MODE=jwt`, `ENVIRONMENT=test`, PostgreSQL DB `intellilearn_test`). Static Live Preview (`:5500`) and `file://` are explicitly blocked as unsupported origins.
- **Root Causes & Fixes:**
  1. **Weekly Timetable:** Compact Week tiles still rendered multi-row metadata and always-visible buttons. Converted Week view to Month-like compact `.calendar-week-item` rows with expandable inline `.calendar-week-detail` panels inside each day column, `Open day` navigation, `Complete`/`Reopen`, and `•••` More actions (`Edit / reschedule`, `Skip session`, `Open Material`, `Open Quiz`, `Delete`) (`planner-calendar.js`, `pages.css`, `04_planner_recommendations_analytics.spec.mjs`).
  2. **Analytics Consistency:** Confirmed single `renderAnalyticsPage` source file (`analytics.js`); eliminated stale ES module browser caching by adding `Cache-Control: no-cache` on static frontend responses (`main.py`, verified in `test_frontend_shell.py`) and removing the `:5500 -> :8000` (`single_user`) fallback (`config.js`).
  3. **Duplicate Sign Out:** Removed persistent `.sidebar__signout-btn` and modal Sign out button in `shell.js`; retained one dedicated `.account-menu__signout-btn` inside `#prefs-popover` accessible from both sidebar identity footer and topbar account button (`shell.js`, `08_two_account_isolation.spec.mjs`).
  4. **Selector Underline:** Replaced `.subnav` bottom border with `.calendar-view-tabs` inside `.calendar-toolbar` (`planner-calendar.js`, `pages.css`, `04_planner_recommendations_analytics.spec.mjs`).
  5. **Auth-First Entry Points:** Removed `5500 -> 8000` redirect and failed closed on `port 5500` / `file://` (`getUnsupportedOriginReason` in `config.js`, `renderUnsupportedOriginPage` in `auth.js`); added `DOMContentLoaded` boot guard + post-logout `popstate` guard + `lastSignedInUserId` validation on `postLoginRedirect` (`router.js`, `state.js`, `api.js`, `auth.js`).
- **Verification Executed (after final edit):**
  - `alembic check`: clean (`No new upgrade operations detected.`)
  - `ruff check app tests` & `ruff format --check app tests`: `All checks passed!`, `151 files already formatted`
  - `mypy app`: `Success: no issues found in 98 source files`
  - `pytest -q --tb=short`: `127 passed, 1 skipped in 123.90s`
  - `node --check` on all `frontend/js/**/*.js`: passed
  - `node --test tests\composer_keyboard.test.mjs tests\sanitize.test.mjs tests\planner_calendar.test.mjs tests\analytics_summary.test.mjs`: `20 passed, 0 failed`
  - Playwright standard (`01`–`07`): `7 passed`
  - Playwright JWT (`08`): `2 passed`
- **Known Limitations:** `ENVIRONMENT=test` has no real `SMTP_HOST` configured, so registration verification emails use the non-prod development outbox (`data/tmp/dev_outbox.txt` / `/api/v1/auth/dev-outbox`). External pre-existing `:8000` server runs separately outside this task's supported JWT entry point.


---
## Final Polish, Mobile QA & Release Candidate Verification
- **Date:** 2026-12-17
- **Branch / Baseline:** `main` @ `3288b4a22c9633725e927928dc04e6a5a153cf0f`
- **Target Runtime:** `http://127.0.0.1:8010` (`ENVIRONMENT=test`, `AUTH_MODE=jwt`, PostgreSQL DB `intellilearn_test`)
- **Fixes Implemented (Verified):**
  1. **Topic Count Consistency (Issue 1):** Added `countDisplayTopics()` and `formatTopicCountLabel()` in `frontend/js/shell.js`; updated `frontend/js/pages/course-overview.js` (`flatTopics.length`) and `frontend/js/pages/courses.js` so empty courses consistently show `0 topics` in Dashboard and `0` in Course Overview while excluding the hidden default `General` placeholder.
  2. **Responsive Subject Nav & 7-Day Planner (Issue 2):** Added `@media (max-width: 768px)` wrapped pill layout for `.subject-nav` in `frontend/css/base.css` and updated `.calendar-week-grid` in `frontend/css/pages.css` to a 2-column grid (`<= 1120px`) and 1-column stack (`<= 639px`) with `overflow-x: visible`, preserving all 7 days with zero horizontal scrolling.
  3. **Form Accessibility & Autocomplete (Issue 3):** Added `id`/`name` to filter and modal `<select>` elements in `frontend/js/ui/planner-calendar.js`, `frontend/js/pages/quizzes.js`, and `frontend/js/pages/study-partner.js`; added `autocomplete="new-password"` to `#auth-reset-pw`, `autocomplete="email"`/`one-time-code`, and `name` attributes in `frontend/js/pages/auth.js`.
  4. **Unit Tests:** Added `frontend/tests/topic_count_and_a11y.test.mjs` and updated `frontend/package.json` `test:unit`.
- **Verification Executed (after final edit):**
  - `node --check` on all modified JS files: passed
  - `npm run test:unit` (in `frontend/`): `25 passed, 0 failed`
  - `pytest backend/tests/unit/test_config.py backend/tests/unit/test_models.py backend/tests/unit/test_smoke.py backend/tests/api/test_courses_topics.py -q`: `20 passed in 22.79s`
  - Playwright 4-viewport (`1440×900`, `768×1024`, `390×844`, `360×800`) × 2-theme (`light`, `dark`) verification (`44` checks): `0` page-level overflows, `0` `.subject-nav` overflows, `0` `.calendar-week-scroll` overflows, `0` `<select>`s missing `id`/`name`, `0` console/page errors, `0` HTTP `500`s.
  - Full acceptance report recorded in `docs/FINAL_ACCEPTANCE_REPORT.md`.


---
## Secure Per-User Groq API Key Setup (BYOK)
- **Date:** 2026-12-17
- **Scope:** Implemented end-to-end Bring Your Own Key (BYOK) for Groq across DB, backend crypto, centralized provider resolution, all AI workflows, and frontend Setup UI.
- **Database Migration:** Added `backend/alembic/versions/0005_user_llm_keys.py` (`user_llm_keys` table) and applied `alembic upgrade head` against `intellilearn_test` (`0005_user_llm_keys (head)`). Original `intellilearn` DB untouched.
- **Backend & Security:**
  - Added `cryptography==51.0.1` (`backend/requirements.txt`), `backend/app/core/crypto.py` (Fernet encryption/decryption + `mask_api_key`), `LLM_KEY_ENCRYPTION_SECRET` setting & production validation (`backend/app/core/config.py`, `.env.example`), and `gsk_...` redaction (`backend/app/core/logging.py`).
  - Added `UserLLMKey` (`backend/app/modules/users/models.py`), schemas (`users/schemas.py`), `users/byok.py` (`resolve_user_llm_provider`, `save_user_llm_key`, `delete_user_llm_key`, `verify_user_llm_key`), and `/api/v1/users/me/llm-key*` endpoints (`users/router.py`).
  - Replaced global `get_llm_provider(settings)` with `resolve_user_llm_provider` in `study_partner/service.py`, `quizzes/service.py` (create + background `run_quiz_generation`), and `rag/ingestion.py` (`_classify_and_link_topics`). Added `LLMAuthenticationError` (`401`/`403`) and `GroqProvider.test_connection()` (`ai/llm/base.py`, `providers/groq.py`, `factory.py`).
- **Frontend UI:** Added BYOK API methods (`frontend/js/api.js`), `frontend/js/ui/setup-modal.js`, **Setup** action alongside **Sign out** in `frontend/js/shell.js`, and styles in `frontend/css/pages.css`.
- **Verification Executed:**
  - `ruff format --check` & `ruff check`: passed (`All checks passed!`)
  - `mypy app`: passed (`Success: no issues found in 100 source files`)
  - `node --check` & `npm run test:unit` (in `frontend/`): `25 passed, 0 failed`
  - `pytest`: verified in `backend/tests/security/test_byok_groq.py` + regression suites.


---
## Developer Startup Reliability & Fresh-Clone Setup
- **Date:** 2026-12-17
- **Root Cause:** Running bare `uvicorn` without `ENVIRONMENT=test` / `AUTH_MODE=jwt` defaulted to `.env` (`development` / `single_user`) and connected to the unmigrated `intellilearn` DB (`0001_initial`), while `lifespan()` swallowed `SQLAlchemyError` (`UndefinedColumn: users.email_verified`) as `startup_db_tasks_skipped_db_unavailable` instead of failing fast.
- **Changes:**
  - Added `SchemaMismatchError`, `get_expected_alembic_head()`, and `validate_database_schema()` in `backend/app/core/db.py`, wired into `lifespan()` in `backend/app/main.py` (using `OperationalError` only for unavailable-DB handling).
  - Created `scripts/run-local.ps1` one-command launcher with repo-root resolution, `.venv` check, Windows User `LLM_KEY_ENCRYPTION_SECRET` loading, port-conflict diagnostics, DB/Alembic preflight, and zero secret printing.
  - Added `backend/tests/unit/test_db_schema.py` and updated `README.md` and `docs/10_DEV_GUIDE.md` with fresh-clone setup, everyday usage, environment matrix, and troubleshooting.
