<div align="center">

# IntelliLearn

### *Learn smarter. Adapt continuously.*

An AI-powered adaptive learning platform that organizes academic coursework, identifies knowledge gaps, personalizes study recommendations, and provides a source-grounded AI Study Partner.

[![CI](https://github.com/DivyankBaluni/IntelliLearn/actions/workflows/ci.yml/badge.svg)](https://github.com/DivyankBaluni/IntelliLearn/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-171614?style=flat-square&logo=python&logoColor=b4a2f8&labelColor=272521&color=5b46b5)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165-171614?style=flat-square&logo=fastapi&logoColor=b4a2f8&labelColor=272521&color=5b46b5)
![PostgreSQL 15+](https://img.shields.io/badge/PostgreSQL-15%2B-171614?style=flat-square&logo=postgresql&logoColor=b4a2f8&labelColor=272521&color=5b46b5)
![SQLAlchemy 2.0](https://img.shields.io/badge/SQLAlchemy-2.1-171614?style=flat-square&labelColor=272521&color=5b46b5)
![FAISS](https://img.shields.io/badge/RAG-FAISS%20%2B%20MiniLM-171614?style=flat-square&labelColor=272521&color=5b46b5)
![Groq](https://img.shields.io/badge/LLM-Groq%20BYOK-171614?style=flat-square&labelColor=272521&color=5b46b5)
![Frontend](https://img.shields.io/badge/Frontend-HTML%20%2F%20CSS%20%2F%20ES%20Modules-171614?style=flat-square&labelColor=272521&color=5b46b5)

[Overview](#project-overview) · [Features](#key-features) · [Screenshots](#product-screenshots) · [Architecture](#architecture) · [Workflow](#learning-workflow) · [Tech Stack](#technology-stack) · [Quickstart](#quickstart--windows) · [BYOK Setup](#byok-setup) · [Testing](#testing-and-quality) · [Security](#security-and-privacy) · [Docs](#documentation) · [Roadmap](#roadmap-and-limitations)

</div>

---

## Project Overview

Academic study materials often live across disconnected PDFs, slide decks, and notes, making it difficult to track which topics are actually mastered, which prerequisites are blocking progress, and what to revise next. Generic chatbots can answer isolated questions, but they rarely ground responses in a student's own course materials or connect practice results to a structured study plan.

**IntelliLearn** addresses this by uniting course organization, retrieval-augmented generation (RAG), deterministic quizzing, mastery estimation, and cross-course scheduling in a single self-hosted modular monolith:

- **Intended users:** University students and self-directed learners managing multi-subject coursework and exam preparation.
- **Why adaptive learning:** By estimating topic-level mastery from quiz performance and recency, IntelliLearn surfaces weak or stale topics, explains *why* a topic is prioritized, and schedules targeted study blocks around real weekly availability.
- **Central product idea:** Every learning signal stays connected—uploaded PDFs feed per-course vector indexes, Study Partner answers cite exact pages, quizzes test those same chunks with deterministic backend grading, and results update mastery, recommendations, and the Global Study Timetable.

---

## Key Features

- **Multi-user authentication:** JWT access tokens (`AUTH_MODE=jwt`), `argon2id` password hashing, email verification (with local dev outbox or SMTP), `HttpOnly` `SameSite=Strict` refresh-token rotation, password reset, and strict per-user `404` resource isolation.
- **Course and material management:** Create courses, organize nested topic trees, define prerequisite DAGs with cycle detection, and upload validated PDF study materials.
- **PDF processing and topic extraction:** Subprocess-isolated PyMuPDF extraction with timeouts, text cleaning, page-aware overlapping chunking, and automatic topic classification.
- **Adaptive recommendations:** 3-phase adaptive recommendation engine that ranks what to study next (prerequisites, weak topics, stale/unassessed areas) with explicit human-readable rationales.
- **AI Study Partner with source-grounded responses:** Per-course FAISS + `all-MiniLM-L6-v2` retrieval supporting Q&A, summarize, and explain modes with page-cited source cards and post-generation groundedness validation.
- **Quiz generation and evaluation:** Chunk-grounded MCQ generation with schema validation and option shuffling, answer-key hiding prior to submission, and deterministic backend grading with per-question explanations.
- **Global study planner:** Cross-course Global Study Timetable with weekly availability rules, date exceptions, overlap/conflict detection, overdue tracking, and session adjustments.
- **Learning analytics:** Bayesian/time-decayed topic mastery (`strong`, `developing`, `weak`, `unassessed`), hand-written SVG charts, and an offline ML evaluation/registry pipeline with automatic baseline fallback.
- **BYOK Groq API key configuration:** Per-user Groq API key management through **Profile → Setup**, encrypted server-side with Fernet.

---

## Product Screenshots

> No screenshot assets are currently committed to the repository (`data/tmp/` is git-ignored). The table below tracks the prioritized screens to capture in both **Paper Light** and **Ink Graphite Dark** themes across desktop and mobile viewports before publishing visual previews.

| Screen | Status | Planned Asset Path | Notes |
|---|---|---|---|
| **Dashboard** | Pending capture | `docs/assets/screenshots/dashboard.png` | Active courses, mastery overview, next study focus |
| **Course Overview** | Pending capture | `docs/assets/screenshots/course-overview.png` | Topic tree, prerequisites, material readiness |
| **Study Partner** | Pending capture | `docs/assets/screenshots/study-partner.png` | Grounded response with `[S#]` citations and source cards |
| **Weekly Planner** | Pending capture | `docs/assets/screenshots/weekly-planner.png` | Cross-course Global Study Timetable & availability |
| **Quiz Interface** | Pending capture | `docs/assets/screenshots/quiz-interface.png` | Generated MCQ attempt and graded explanation view |
| **Profile & Setup** | Pending capture | `docs/assets/screenshots/profile-setup.png` | BYOK Groq API key test/save status modal |

---

## Architecture

IntelliLearn is built as a **single-worker modular monolith** (`FastAPI` + `PostgreSQL 15+` + in-process `FAISS` and CPU `sentence-transformers`) serving a **Vanilla HTML/CSS/ES Modules SPA** (`SERVE_FRONTEND=true`).

> **Note:** The current application frontend is the Vanilla HTML/CSS/JavaScript SPA in [`frontend/`](frontend/). Any React redesign lives in a separate experimental worktree and is not part of the current production application.

```mermaid
flowchart LR
  subgraph Client["Browser Client"]
    SPA["Vanilla HTML / CSS / ES Modules SPA"]
  end

  subgraph Backend["FastAPI Modular Monolith (Single Worker)"]
    API["REST API (/api/v1) + OpenAPI"]
    AUTH["Auth & Per-User Isolation<br/>(JWT, Argon2id, HttpOnly Refresh)"]
    PDF["PDF Pipeline<br/>(PyMuPDF Subprocess + Chunker + Topic Extractor)"]
    RAG["RAG Retrieval<br/>(all-MiniLM-L6-v2 + Per-Course FAISS)"]
    BYOK["BYOK Resolver & Validators<br/>(Fernet Decrypt + Schema/Grounding Checks)"]
    ADAPT["Mastery, Recommendations<br/>& Global Planner Engine"]
  end

  subgraph Storage["Local Persistence"]
    PG[("PostgreSQL 15+<br/>(SQLAlchemy 2.0 + Alembic, 21 Tables)")]
    FS[("data/<br/>(uploads, FAISS indexes, ML artifacts)")]
  end

  GROQ[["Groq Cloud LLM API"]]

  SPA -- "HTTPS / JSON" --> API
  API --> AUTH
  API --> PDF
  API --> RAG
  API --> BYOK
  API --> ADAPT
  AUTH --> PG
  PDF --> FS
  PDF --> PG
  RAG --> FS
  RAG --> PG
  ADAPT --> PG
  BYOK --> PG
  BYOK -- "Per-user decrypted key" --> GROQ
```

---

## Learning Workflow

1. **Create or select a course:** Set up a subject workspace and organize its curriculum.
2. **Upload learning materials:** Upload course PDFs (`MAX_UPLOAD_MB=25`, `MAX_PDF_PAGES=500`) for asynchronous extraction, cleaning, chunking, and embedding.
3. **Extract topics and prerequisites:** Review automatically extracted topics or refine the topic tree and prerequisite links.
4. **Learn with Study Partner:** Ask questions, summarize materials, or request explanations grounded in retrieved course chunks with page citations.
5. **Attempt quizzes:** Generate topic- or course-scoped MCQs and submit answers for deterministic backend grading.
6. **Update mastery and learning signals:** Quiz submissions record `learning_events` and recompute time-decayed `topic_mastery` scores.
7. **Receive adaptive recommendations:** Review ranked next-study suggestions with explicit rationales tied to mastery and prerequisites.
8. **Plan the next sessions:** Generate or adjust study blocks in the cross-course Global Study Timetable based on weekly availability.

---

## Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Frontend** | HTML5, CSS3, Vanilla JavaScript (ES Modules) | Zero-framework SPA served by FastAPI (`SERVE_FRONTEND=true`), Paper Light & Ink Graphite Dark themes |
| **Backend** | Python 3.12, FastAPI `0.165.2`, Uvicorn `0.55.0`, Pydantic `2.14.4` | Modular monolith REST API, request validation, background ingestion & quiz tasks |
| **Database** | PostgreSQL 15+, SQLAlchemy `2.1.10`, Alembic `1.20.1`, psycopg `3.3.9` | 21 relational tables, typed `Mapped[]` ORM models, versioned migrations |
| **AI / ML / RAG** | `pymupdf 2.2`, `sentence-transformers 6.3.0` (`all-MiniLM-L6-v2`), `faiss-cpu 1.16.1`, `scikit-learn 1.9.1`, `pandas 3.1.2`, `httpx 0.29.0` | Subprocess PDF parsing, 384-d embeddings, per-course FAISS indexes, Groq adapter, offline ML pipeline |
| **Security** | `argon2-cffi 25.1.0`, `pyjwt 2.15.1`, `cryptography 51.0.1`, `slowapi 0.1.10` | Argon2id hashing, JWT + refresh rotation, Fernet BYOK encryption, rate limiting |
| **Tooling & QA** | `pytest 9.2.0`, `ruff 0.17.6`, `mypy 2.4.1`, `pip-audit 2.10.1`, Node `node:test`, Playwright `1.65.2`, `@axe-core/playwright` | Backend/frontend unit tests, static analysis, secret scanning (`gitleaks`), E2E & accessibility checks |

<details>
<summary><strong>API Overview (<code>/api/v1</code> route groups)</strong></summary>

IntelliLearn exposes a versioned REST API under `/api/v1` (interactive OpenAPI docs available locally at `/docs-api`):

| Router / Tag | Prefix | Responsibilities |
|---|---|---|
| `system` | `/api/v1/health` | Liveness, DB connectivity, vector store, embedder, and LLM status |
| `auth` | `/api/v1/auth` | Registration, email verification, login, refresh rotation, logout, password reset, dev outbox |
| `users` | `/api/v1/users` | Current user profile (`/me`) and per-user BYOK Groq key test/save/status/delete |
| `courses` | `/api/v1/courses` | Course CRUD and ownership-scoped summaries |
| `topics` | `/api/v1` | Topic tree CRUD, prerequisite links, cycle prevention, progress |
| `materials` | `/api/v1` | PDF upload, validation, processing status polling, reprocessing, deletion |
| `study_partner` | `/api/v1` | Grounded Q&A, summarize, explain, conversation history, cited sources |
| `quizzes` | `/api/v1` | Async quiz generation, attempt lifecycle, deterministic grading, explanations |
| `analytics` | `/api/v1` | Topic mastery breakdown, overview metrics, recent learning events |
| `recommendations` | `/api/v1` | 3-phase adaptive study recommendations with rationales |
| `planner` / `global-planner` | `/api/v1` | Course plans, global weekly timetable, availability rules, conflict/overdue handling |
| `ml` | `/api/v1` | ML model registry status and active predictor metadata |

See [`docs/04_API_SPECIFICATION.md`](docs/04_API_SPECIFICATION.md) for the full contract.

</details>

---

## Quickstart — Windows

### Prerequisites

- **Python 3.12.x** (64-bit)
- **PostgreSQL 15+** installed natively on Windows with the service running
- **Git**
- *(Optional)* **Node.js 20+** for running frontend unit tests and JS syntax checks

### 1. Clone and create a virtual environment

```powershell
git clone https://github.com/DivyankBaluni/IntelliLearn.git
cd IntelliLearn
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r backend/requirements.txt -r backend/requirements-dev.txt
```

### 2. Create local PostgreSQL databases

Connect with `psql -U postgres` and create the application user and databases:

```sql
CREATE USER intellilearn WITH PASSWORD 'choose-a-strong-password';
CREATE DATABASE intellilearn OWNER intellilearn;
CREATE DATABASE intellilearn_test OWNER intellilearn;
```

### 3. Configure `.env`

Copy `.env.example` to `.env` (never commit `.env`):

```powershell
copy .env.example .env
```

Update `.env` with your local values:
- `DATABASE_URL` and `TEST_DATABASE_URL`: set your PostgreSQL username/password.
- `JWT_SECRET_KEY`: generate a secret with `.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(64))"`.
- `LLM_PROVIDER=groq` and `LLM_MODEL=openai/gpt-oss-120b` (or `fake` for offline testing without an external LLM).
- `LLM_API_KEY`: leave as `CHANGE_ME` if users will supply their own keys via BYOK (**Profile → Setup**).

### 4. Generate a dedicated BYOK encryption secret

Generate a dedicated Fernet key for `LLM_KEY_ENCRYPTION_SECRET` (never reuse `JWT_SECRET_KEY`, and never print or commit the key):

```powershell
$k = .\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
[Environment]::SetEnvironmentVariable("LLM_KEY_ENCRYPTION_SECRET", $k.Trim(), "User")
Remove-Variable k
```

### 5. Run database migrations

Apply Alembic migrations to the local multi-user dev/test database (`intellilearn_test`):

```powershell
$env:ENVIRONMENT = "test"
.\.venv\Scripts\alembic.exe -c backend/alembic.ini upgrade head
```

### 6. Start IntelliLearn

Use the launcher script (performs config, encryption-secret, DB connectivity, Alembic head, and port preflight checks):

```powershell
.\scripts\run-local.ps1
```

Open in your browser:
- **Application:** `http://127.0.0.1:8010/`
- **Swagger / OpenAPI:** `http://127.0.0.1:8010/docs-api`

<details>
<summary><strong>Environments & Troubleshooting</strong></summary>

| Mode | Database | Auth | How it runs |
|---|---|---|---|
| **Local multi-user dev** | `TEST_DATABASE_URL` (`intellilearn_test`) | `jwt` | `.\scripts\run-local.ps1` (`ENVIRONMENT=test`, `AUTH_MODE=jwt`) |
| **Automated tests** | `TEST_DATABASE_URL` (`intellilearn_test`) | `single_user` / `jwt` | `pytest` from `backend/` |
| **Production / staging** | `DATABASE_URL` | `jwt` | `ENVIRONMENT=production`, `COOKIE_SECURE=true`, `validate_runtime()` enforced |

- **Port `8010` already in use:** `run-local.ps1` prints the owning PID and `Stop-Process -Id <PID> -Force`, or pass `-Port 8011`.
- **PostgreSQL connection failed:** Verify the Windows PostgreSQL service is running and `.env` credentials match.
- **`SchemaMismatchError`:** Run `$env:ENVIRONMENT = "test"; .\.venv\Scripts\alembic.exe -c backend/alembic.ini upgrade head`.
- **Missing `LLM_KEY_ENCRYPTION_SECRET`:** Re-run Step 4 to persist the Fernet key in your Windows User environment or `.env`.

</details>

---

## BYOK Setup

IntelliLearn uses a **Bring Your Own Key (BYOK)** model for Groq inference so each user supplies and controls their own API key:

1. Register or sign in at `http://127.0.0.1:8010/`.
2. Open your profile menu in the sidebar/header and select **Setup**.
3. Paste your Groq API key, click **Test Key** to verify connectivity, and click **Save Key**.
4. Keys are encrypted server-side using Fernet (`LLM_KEY_ENCRYPTION_SECRET`) before storage in `user_llm_keys`.
5. Plaintext API keys are **never** returned in API responses (only masked hints and status metadata are exposed) and are redacted from application logs.

---

## Testing and Quality

[![CI](https://github.com/DivyankBaluni/IntelliLearn/actions/workflows/ci.yml/badge.svg)](https://github.com/DivyankBaluni/IntelliLearn/actions/workflows/ci.yml)

Run checks locally from the repository root:

```powershell
# Backend unit tests (matches CI)
Push-Location backend
..\.venv\Scripts\pytest.exe -m "not live and not slow" tests/unit
Pop-Location

# Full backend non-live, non-slow suite (requires migrated TEST_DATABASE_URL)
Push-Location backend
..\.venv\Scripts\pytest.exe -m "not live and not slow"
Pop-Location

# Ruff lint & format
Push-Location backend
..\.venv\Scripts\ruff.exe check .
..\.venv\Scripts\ruff.exe format --check .
Pop-Location

# Mypy static type check
Push-Location backend
..\.venv\Scripts\mypy.exe app/core
Pop-Location

# Frontend unit tests
Push-Location frontend
npm run test:unit
Pop-Location

# JavaScript syntax check across frontend ES modules
Get-ChildItem -Path frontend/js -Recurse -Filter *.js | ForEach-Object { node --check $_.FullName }
```

---

## Security and Privacy

### Implemented Controls

- **Password hashing:** `argon2-cffi` (Argon2id) for all user credentials.
- **Session management:** Short-lived JWT access tokens paired with `HttpOnly`, `SameSite=Strict` refresh tokens stored hashed in PostgreSQL with rotation on refresh.
- **User data isolation:** Every database query and vector-store lookup is scoped to `current_user.id`; cross-user resource access returns `404`.
- **BYOK encryption & key handling:** Per-user Groq keys are Fernet-encrypted at rest using `LLM_KEY_ENCRYPTION_SECRET` (validated not to reuse `JWT_SECRET_KEY`), never returned in plaintext, and redacted in structured logs.
- **RAG source grounding & untrusted input:** PDF text extraction runs in an isolated subprocess with timeouts; retrieved document chunks are wrapped as untrusted XML data in prompts; Study Partner and quiz outputs are validated against schemas and source citations before storage or display.

### Local Development vs. Production Requirements

- **Local development (`ENVIRONMENT=test` / `development`):** Uses `COOKIE_SECURE=false` over `http://127.0.0.1`, a local email outbox for verification/reset tokens when SMTP is unconfigured, and optional `FakeLLMProvider` for tests.
- **Production (`ENVIRONMENT=production`):** `Settings.validate_runtime()` fails closed if `AUTH_MODE=single_user`, `LLM_PROVIDER=fake`, `COOKIE_SECURE=false`, wildcard `CORS_ORIGINS`/`ALLOWED_HOSTS`, non-loopback `API_HOST` without a TLS reverse proxy, or weak/missing `JWT_SECRET_KEY` / `LLM_KEY_ENCRYPTION_SECRET`.
- IntelliLearn is **not** currently production-hosted; see [`docs/STAGING_DEPLOYMENT_READINESS.md`](docs/STAGING_DEPLOYMENT_READINESS.md) for deployment prerequisites.

---

## Project Structure

```text
IntelliLearn/
├── .github/workflows/       # GitHub Actions CI (lint, PostgreSQL-backed unit tests, gitleaks audit)
├── backend/
│   ├── alembic/             # Database migrations (0001_initial .. 0005_user_llm_keys)
│   ├── app/
│   │   ├── ai/              # LLM provider protocol, Groq/Fake adapters, prompts, validators, workflows
│   │   ├── core/            # Config, DB/schema validation, crypto, security, errors, logging, events
│   │   ├── ml/              # Leakage-safe features, datasets, training, evaluation, registry, predictor
│   │   ├── modules/         # Domain modules: analytics, courses, materials, ml_registry, planner,
│   │   │                    #   quizzes, recommendations, study_partner, topics, users
│   │   ├── rag/             # Subprocess PDF extraction, cleaning, chunking, embedder, FAISS store
│   │   └── main.py          # FastAPI app factory, lifespan, middleware, system router
│   ├── tests/               # Unit, API, integration, and security test suites + TRACEABILITY.md
│   ├── pyproject.toml       # Ruff, Mypy, and Pytest configuration
│   └── requirements*.txt    # Pinned runtime and dev dependencies
├── frontend/
│   ├── css/                 # Design tokens (Paper Light & Ink Graphite Dark), base, components, pages
│   ├── js/                  # ES module SPA shell, router, API client, UI components, page views
│   ├── tests/               # Node unit tests & Playwright E2E/axe accessibility specs
│   └── index.html           # SPA entry point
├── scripts/
│   ├── run-local.ps1        # Windows local launcher with preflight config/DB/schema checks
│   ├── calibrate_retrieval.py
│   └── check_index.py
├── docs/                    # Authoritative architecture, API, DB, security, testing, and UI specs
├── .env.example             # Environment variable template (no real secrets)
├── AGENTS.md                # Coding-agent rules and invariants
├── CODE_QUALITY.md          # Code quality standards
└── PROJECT_ENGINEERING_LOG.md
```

---

## Documentation

| Document | Description |
|---|---|
| [`docs/01_PRD_AND_USER_FLOWS.md`](docs/01_PRD_AND_USER_FLOWS.md) | Product requirements, scope tiers, user flows, and acceptance criteria |
| [`docs/02_ARCHITECTURE.md`](docs/02_ARCHITECTURE.md) | System design, modular monolith boundaries, and technology decisions |
| [`docs/DESIGN.md`](docs/DESIGN.md) | Frontend design system (Paper Light & Ink Graphite Dark tokens and components) |
| [`docs/03_DATABASE.md`](docs/03_DATABASE.md) | Relational schema and ER documentation (21 tables) |
| [`docs/04_API_SPECIFICATION.md`](docs/04_API_SPECIFICATION.md) | Full `/api/v1` endpoint contract, schemas, and error codes |
| [`docs/05_AI_LLM_RAG_AGENTS.md`](docs/05_AI_LLM_RAG_AGENTS.md) | LLM abstraction, prompt templates, output validators, and RAG workflows |
| [`docs/06_ML_ENGINE.md`](docs/06_ML_ENGINE.md) | Mastery estimation, offline ML evaluation, recommendations, and planner logic |
| [`docs/07_SECURITY.md`](docs/07_SECURITY.md) | Authentication, isolation, encryption, and security invariants |
| [`docs/08_TESTING_AND_DEBUGGING.md`](docs/08_TESTING_AND_DEBUGGING.md) | Test strategy, markers, and troubleshooting |
| [`docs/09_ROADMAP_AND_TASKS.md`](docs/09_ROADMAP_AND_TASKS.md) | Development phases, task breakdown, and post-MVP roadmap |
| [`docs/10_DEV_GUIDE.md`](docs/10_DEV_GUIDE.md) | Detailed environment setup, variables, and coding standards |
| [`docs/11_DECISIONS_AND_RISKS.md`](docs/11_DECISIONS_AND_RISKS.md) | Approved architectural decisions, open decisions, and risk register |
| [`docs/MANUAL_TESTING_GUIDE.md`](docs/MANUAL_TESTING_GUIDE.md) | Step-by-step manual functional verification guide |
| [`docs/MANUAL_SECURITY_TESTING_GUIDE.md`](docs/MANUAL_SECURITY_TESTING_GUIDE.md) | Manual authentication, isolation, and security testing guide |
| [`docs/BUGS_AND_FIXES.md`](docs/BUGS_AND_FIXES.md) | Confirmed bugs, root causes, fixes, and regression references |
| [`docs/FINAL_ACCEPTANCE_REPORT.md`](docs/FINAL_ACCEPTANCE_REPORT.md) | Real-account browser acceptance audit and mobile QA report |
| [`docs/STAGING_DEPLOYMENT_READINESS.md`](docs/STAGING_DEPLOYMENT_READINESS.md) | Staging readiness checklist and reverse-proxy deployment notes |
| [`AGENTS.md`](AGENTS.md) / [`CODE_QUALITY.md`](CODE_QUALITY.md) | Agent operating rules and code quality standards |

---

## Roadmap and Limitations

### Completed (Current `main` Branch)
- Single-worker modular monolith backend (`FastAPI`, `SQLAlchemy 2.0`, `PostgreSQL 15+`, `Alembic`).
- Multi-user JWT authentication (`argon2id`, email verification, refresh-token rotation, password reset, per-user isolation).
- Subprocess PDF ingestion, per-course FAISS RAG, grounded Study Partner (`qa`, `summarize`, `explain`), and deterministic MCQ quizzes.
- Time-decayed topic mastery, 3-phase adaptive recommendations, cross-course Global Study Timetable, and encrypted BYOK Groq key setup.

### Planned / Future Scope
- **React frontend migration:** Separate experimental worktree migrating the Vanilla JS SPA to React against the frozen `/api/v1` OpenAPI contract.
- **Lecture & meeting intelligence:** Audio/video upload, transcription, and transcript indexing into the course RAG pipeline.
- **Vector scale-out & OCR:** `PgVectorStore` for multi-worker deployments and optional OCR for scanned PDFs.
- **Learned knowledge tracing & spaced repetition:** Comparing sequence/BKT/IRT models against baselines once sufficient real multi-user data exists.
- **Production deployment & efficacy study:** Managed PostgreSQL, TLS, observability, and controlled evaluation.

### Limitations
- Mastery scores are statistical estimates derived from quiz attempts and recency, not certified skill assessments.
- Single-student or small-sample data cannot support generalization claims; no claim is made that IntelliLearn improves learning outcomes.
