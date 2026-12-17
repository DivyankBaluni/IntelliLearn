# 10 - Installation, Environment Configuration and Code Quality Standards

| | |
|---|---|
| **Status** | Specification v1.0 (5 Dec 2026) |
| **Authoritative for** | Setup procedure, every environment variable, run/test commands, coding and review standards. The root `README.md` is a short version of sections 1-5 and must not diverge from them |
| **Reference machine** | Windows 10/11 64-bit, Intel i5-12450H, 16 GB RAM, NVIDIA RTX 3050 4 GB (GPU **not required**) |

---

## 1. Prerequisites

| Tool | Version | Notes |
|---|---|---|
| Python | 3.12.x (required) | `python --version`; create `.venv` with the Python 3.12 launcher |
| PostgreSQL | 15 or newer | Native Windows installation; PostgreSQL service must be running |
| Git | any recent | |
| Microsoft Visual C++ Redistributable (x64) | current | needed by some Windows wheels (torch, faiss) |
| Internet | first run | downloads the embedding model (~90 MB) once; LLM API at runtime |
| Node.js | optional, 20+ | only to run `node --test` for `sanitize.js` unit tests |

## 2. Database setup

**Native PostgreSQL (required project setup):**
```sql
CREATE USER intellilearn WITH PASSWORD 'choose-a-strong-password';
CREATE DATABASE intellilearn OWNER intellilearn;
CREATE DATABASE intellilearn_test OWNER intellilearn;
```
The password you choose must appear in both `DATABASE_URL` and `TEST_DATABASE_URL`. The app role needs no superuser rights.

## 3. Python environment and dependencies (PowerShell)

```powershell
git clone <your-repo-url> intellilearn ; cd intellilearn
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip

# 1) CPU-only PyTorch first (avoids a multi-GB CUDA download; MiniLM runs fine on CPU)
pip install torch --index-url https://download.pytorch.org/whl/cpu

# 2) project dependencies
pip install -r backend/requirements.txt -r backend/requirements-dev.txt

# 3) pre-commit hooks
pre-commit install
```
Rules: pin exact versions after the first successful Python 3.12 install (`pip freeze` reviewed, not blindly dumped); install **only** the LLM SDK of the chosen provider; if a package has no compatible Python 3.12 Windows wheel, stop and report the blocker rather than silently downgrading Python or compiling an unsupported dependency from source. Optional GPU use (`EMBEDDING_DEVICE=cuda`) needs a matching CUDA torch build and is not required by any acceptance criterion.

Pre-download the embedding model once:
```powershell
python -c "from sentence_transformers import SentenceTransformer as S; S('sentence-transformers/all-MiniLM-L6-v2')"
```

## 4. Environment variables (authoritative; `.env.example` mirrors this table)

Copy `.env.example` to `.env` (repo root). `.env` is git-ignored. Unknown variables are ignored; invalid values stop startup with a clear message.

| Variable | Default / example | Required | Meaning |
|---|---|---|---|
| `ENVIRONMENT` | `development` | yes | `development`, `test`, `production`; production enables startup refusals (`07` section 3.1) |
| `LOG_LEVEL` | `INFO` | no | `DEBUG` only with non-private data |
| `API_HOST`, `API_PORT` | `127.0.0.1`, `8000` | no | Keep loopback in `single_user` mode |
| `AUTH_MODE` | `jwt` | yes | `jwt` (multi-user) or `single_user` (legacy MVP) |
| `SINGLE_USER_EMAIL`, `SINGLE_USER_NAME` | placeholders | single_user | Seeded user identity (not secret) |
| `JWT_SECRET_KEY` | placeholder | jwt only | >= 32 random bytes |
| `JWT_ACCESS_TTL_MINUTES`, `JWT_REFRESH_TTL_DAYS` | `15`, `7` | jwt only | |
| `COOKIE_SECURE` | `false` | jwt only | `true` behind HTTPS |
| `DATABASE_URL` | `postgresql+psycopg://intellilearn:<pw>@localhost:5432/intellilearn` | yes | |
| `TEST_DATABASE_URL` | same, db `intellilearn_test` | for tests | |
| `DATA_DIR` | `./data` | yes | Contains `uploads/`, `indexes/`, `models/`, `reports/`, `eval/`, `tmp/` (created at startup) |
| `MAX_UPLOAD_MB` | `25` | no | |
| `MAX_PDF_PAGES` | `500` | no | |
| `PDF_EXTRACTION_TIMEOUT_SECONDS` | `120` | no | |
| `CORS_ORIGINS` | `http://localhost:5500,http://127.0.0.1:5500` | yes | Comma separated; **no wildcard** |
| `ALLOWED_HOSTS` | empty | no | Comma-separated extra trusted `Host` headers (e.g. Tailscale Funnel `*.ts.net`; no wildcard `*`) |
| `SERVE_FRONTEND` | `true` | no | FastAPI serves `./frontend` at `/` |
| `RATE_LIMIT_LLM_PER_MINUTE` | `20` | no | |
| `LLM_PROVIDER` | `fake` | yes | `fake`, `groq` (D-01 locked to Groq; `fake` for offline dev/tests) |
| `LLM_MODEL` | placeholder | real provider | `openai/gpt-oss-120b` (primary) or `openai/gpt-oss-20b` (fallback) |
| `LLM_API_KEY` | placeholder | optional | Optional dev/admin key; never used as silent fallback for BYOK users |
| `LLM_KEY_ENCRYPTION_SECRET` | placeholder | yes (BYOK) | Dedicated Fernet key for per-user Groq keys (never reuse `JWT_SECRET_KEY`) |
| `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES`, `LLM_MAX_OUTPUT_TOKENS` | `60`, `2`, `1500` | no | |
| `LLM_TEMPERATURE_QA`, `LLM_TEMPERATURE_QUIZ` | `0.2`, `0.4` | no | |
| `EMBEDDING_MODEL`, `EMBEDDING_DIM`, `EMBEDDING_DEVICE`, `EMBEDDING_BATCH_SIZE` | MiniLM-L6-v2, `384`, `cpu`, `32` | no | Dimension must match the model; mismatch flags indexes stale |
| `CHUNK_TARGET_WORDS`, `CHUNK_MAX_WORDS`, `CHUNK_OVERLAP_WORDS` | `180`, `220`, `30` | no | Provisional; validate with the gold set |
| `RETRIEVAL_CANDIDATES`, `RETRIEVAL_TOP_K` | `24`, `6` | no | |
| `RETRIEVAL_MIN_SCORE` | `0.30` | no | **Provisional**; calibrate (`05` section 5.3) |
| `RAG_CONTEXT_MAX_WORDS`, `CHAT_HISTORY_TURNS` | `1800`, `4` | no | |
| `RAG_CONDENSE_QUERY` | `false` | no | COULD-tier query rewriting |
| `MASTERY_WEAK_THRESHOLD`, `MASTERY_STRONG_THRESHOLD` | `0.60`, `0.80` | no | Used by analytics, recommendations, progress |
| `MASTERY_HALF_LIFE_DAYS`, `MASTERY_PRIOR_ALPHA`, `MASTERY_PRIOR_BETA`, `MASTERY_MIN_ATTEMPTS_CONFIDENT` | `14`, `1.0`, `1.0`, `5` | no | Baseline estimator parameters (`06` section 3) |
| `ML_MIN_TRAIN_ROWS` | `300` | no | |
| `ML_RANDOM_SEED` | `42` | no | |
| `ML_PROMOTION_MIN_LOGLOSS_GAIN` | `0.01` | no | |

The Python `Settings` class is the only reader of these variables.

## 5. Running, testing, tooling

```powershell
# recommended one-command local multi-user startup (validates config, DB, Alembic head, and port)
.\scripts\run-local.ps1

# migrate target DB (set $env:ENVIRONMENT="test" first when targeting intellilearn_test)
alembic -c backend/alembic.ini upgrade head

# manual API start (ONE worker; do not pass --workers)
cd backend
uvicorn app.main:app --host 127.0.0.1 --port 8010 --reload

# frontend: with SERVE_FRONTEND=true open http://127.0.0.1:8000/
# or separately:  cd frontend ; python -m http.server 5500 --bind 127.0.0.1   (matches default CORS_ORIGINS)

# tests
cd backend
pytest -m "not live and not slow" --cov=app --cov-report=term-missing

# quality
ruff check . ; ruff format --check . ; mypy app/core app/ai app/rag app/ml
pip-audit

# maintenance
python -m app.rag.reindex --all
python ..\scripts\check_index.py
python -m app.ml.train --source synthetic --feature-set core --no-promote
```
Swagger UI: `http://127.0.0.1:8000/docs-api`. Health: `http://127.0.0.1:8000/api/v1/health`.

First-run checklist: `.env` filled -> DB reachable -> `alembic upgrade head` -> model downloaded -> health shows `db: ok, embedder: ok` -> upload sample PDF -> `ready`. Problems: `08` section 9.

## 6. Code review and quality standards

### 6.1 Style and structure
- Python: ruff (lint + format, line length 100), rule sets `E,F,I,B,UP,S,SIM,C4,PT,DTZ,N`; `S` (bandit-derived) is mandatory. No `print`; use `structlog`. No bare `except`; no `except Exception` without re-raise or a documented reason and logging.
- Typing: full type hints on all public functions; `mypy --strict` on `core`, `ai`, `rag`, `ml`; other packages at least `--check-untyped-defs`.
- Naming: modules `snake_case`; classes `PascalCase`; constants `UPPER_SNAKE`; Pydantic models suffixed `In`/`Out`/`Update`; services expose verbs (`create_course`, `grade_attempt`).
- Docstrings (one-paragraph) on every public service function and workflow: purpose, inputs, raises.
- Layering and dependency rules of `02` section 7 are enforced by `tests/unit/test_layering.py`.
- Frontend: ES modules, `const`/`let`, no globals, no inline event handlers or scripts (CSP), one `fetch` site (`api.js`), no `innerHTML` with dynamic data, CSS variables from `tokens.css`, BEM-like class names, no unused code.
- No duplicated business logic (`02` section 7 rule 5); no hard-coded user-specific data; no magic numbers - thresholds come from `Settings` or named constants documented in `06`.

### 6.2 Database and migrations
- Every schema change is an Alembic migration with a matching ORM change and a test; autogenerate output is reviewed by hand; migrations are never edited after merge.
- Queries select only needed columns for lists; N+1 patterns avoided (`selectinload`/joins); indexes follow `03`.

### 6.3 Review checklist (each PR; mandatory sign-off for auth, uploads, prompts, queries)

| Area | Check |
|---|---|
| Spec | Task id referenced; behaviour matches `04`/`03`; no unapproved dependency/table/endpoint |
| Isolation | Every data access passes through an ownership helper; no query lacks a `user_id`/authorised-course predicate; not-owned returns 404 |
| Validation | Pydantic `extra="forbid"`, bounds, enums; uploads follow `07` section 4 |
| Secrets/logging | No secret or content in logs, errors, fixtures; redaction intact |
| LLM | Prompt in template file with version; untrusted text delimited; output validated; no LLM-decided IDs/dates/scores; call count bounded |
| ML | No leakage (cutoff rule); seeds fixed; provenance recorded; no invented numbers |
| Concurrency/consistency | Transaction boundaries correct; DB/FAISS write order per `05` section 5.1; idempotent task claims |
| Errors | Domain errors raised as `AppError` subclasses; codes match `04`; 5xx contain no internals |
| Tests | New logic covered at the right level; regression test for each fix; CI green; coverage floor holds |
| Docs | If behaviour changed, the owning document is updated in the same PR; spec change log entry if the spec deviates |
| Frontend | Loading/empty/error states; keyboard access; no untrusted `innerHTML`; no third-party hosts |

### 6.4 Git workflow
`main` always green and releasable; short-lived branches `feat/T-xxx-...`, `fix/...`; squash or rebase-merge with Conventional-Commit style messages; tag `v0.1.0-mvp` on 21 Dec; no force-push to `main`; never commit `.env`, `data/`, model artefacts, uploads, or PDFs.

### 6.5 Definition of done (task)
Acceptance criteria met -> tests added and green -> lint/type checks clean -> docs updated -> reviewed against 6.3 -> merged.

## 7. Acceptance criteria for this document
- A fresh clone follows sections 1-5 verbatim and reaches a green `/health` and a `ready` material without undocumented steps (verified in T-503 on a clean checkout/VM or second user profile).
- `.env.example` contains exactly the variables in section 4 (checked by a small test comparing keys to `Settings` fields).
