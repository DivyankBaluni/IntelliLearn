# IntelliLearn

**AI-Powered Adaptive Learning Platform** - upload study PDFs, organise them into courses and topics, ask a grounded AI Study Partner (RAG), take auto-generated quizzes scored deterministically by the backend, see topic-level mastery, get explained recommendations and a personalised study plan.

> **Status: consolidated implementation specification v1.1; implementation not started.** No application code exists yet. `docs/` is the single source of truth for building it.

## At a glance
- **Architecture:** modular monolith - FastAPI + SQLAlchemy/Alembic + PostgreSQL; Vanilla JS frontend (React later).
- **AI:** Sentence Transformers + FAISS + PyMuPDF for RAG; cloud LLM behind a provider abstraction (provider remains open, D-01).
- **ML:** scikit-learn (Logistic Regression, Decision Tree, Random Forest) predicting per-topic performance, compared against baselines; honest evaluation, versioned artefacts. No results are published here because none have been produced yet.
- **Safety principles:** LLM output is validated before it touches data; quiz scoring is deterministic code; retrieved documents are treated as untrusted; secrets live only in `.env`.
- **Approved environment:** Python 3.12.x + native PostgreSQL 15+ on Windows.
- **MVP scope:** single-user; collaboration is a future extension, not an MVP feature.
- **Submission:** working code + live demo + report.
- **Priority:** P0 first; P1 only after P0 is verified.
- **Target dates:** personal MVP 21 Dec 2026, academic deadline 24 Dec 2026 (see `docs/09`).

## Documentation map

| Document | Contents |
|---|---|
| `docs/01_PRD_AND_USER_FLOWS.md` | Requirements, scope tiers, user flows, UI principles, acceptance criteria |
| `docs/02_ARCHITECTURE.md` | System design, software architecture, tech stack decisions, repo structure |
| `docs/03_DATABASE.md` | ER diagram and complete schema (21 tables) |
| `docs/04_API_SPECIFICATION.md` | All 55 `/api/v1` endpoints, schemas, errors |
| `docs/05_AI_LLM_RAG_AGENTS.md` | LLM abstraction, prompts, validation, RAG, workflows |
| `docs/06_ML_ENGINE.md` | ML design, evaluation, mastery, recommendations, planner logic |
| `docs/07_SECURITY.md` | Authentication and security specification |
| `docs/08_TESTING_AND_DEBUGGING.md` | Test strategy and plan, demo script, troubleshooting |
| `docs/09_ROADMAP_AND_TASKS.md` | Phases, schedule, task breakdown, execution rules, future roadmap |
| `docs/10_DEV_GUIDE.md` | Setup, environment variables, code standards |
| `docs/11_DECISIONS_AND_RISKS.md` | Approved decisions, remaining open decisions, assumptions, risks, consistency review, handoff |
| `AGENTS.md` | Mandatory coding-agent operating rules and stop conditions |

## Quick start (full detail in `docs/10_DEV_GUIDE.md`)

Prerequisites: Python 3.12.x, native PostgreSQL 15+, Git.

### 1. First-time setup
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install torch==2.15.0+cpu --index-url https://download.pytorch.org/whl/cpu
pip install -r backend/requirements.txt -r backend/requirements-dev.txt
copy .env.example .env            # then edit .env (never commit it)
alembic -c backend/alembic.ini upgrade head
```

### 2. Starting the backend (and frontend)
1. Open PowerShell at the repository root and activate the virtual environment:
   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```
2. Ensure PostgreSQL 15+ is running and `.env` is configured.
3. Move into `backend/` and start Uvicorn (single worker only):
   ```powershell
   cd backend
   uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
   *(If port `8000` is already in use—for example in a separate worktree—use `--port 8001`.)*

Open `http://127.0.0.1:8000/` (frontend, when `SERVE_FRONTEND=true`) or `http://127.0.0.1:8000/docs-api` (Swagger).

## For the coding agent (Google Antigravity)
Read `AGENTS.md` first, then `docs/11_DECISIONS_AND_RISKS.md` and `docs/09_ROADMAP_AND_TASKS.md`. D-02, D-03, D-09 and D-12 are approved. Only D-01 (real LLM provider), D-05 (dataset strategy) and D-10 (optional early ML work) remain open.

## Limitations (see `docs/06` section 12)
Single-student data cannot support generalisation claims; mastery is an estimate, not a certified skill level; no claim is made that the system improves learning outcomes.
