# IntelliLearn

**AI-Powered Adaptive Learning Platform** - upload study PDFs, organise them into courses and topics, ask a grounded AI Study Partner (RAG), take auto-generated quizzes scored deterministically by the backend, see topic-level mastery, get explained recommendations and a personalised study plan.

> **Status: implemented multi-user release candidate (`main`).** `docs/` is the authoritative specification, testing, and deployment reference.

## At a glance
- **Architecture:** modular monolith — FastAPI + SQLAlchemy 2.0/Alembic + PostgreSQL 15+; Vanilla HTML/CSS/ES Modules SPA (`SERVE_FRONTEND=true`).
- **Authentication:** Multi-user JWT (`AUTH_MODE=jwt`) with `argon2id` passwords, email verification, HttpOnly refresh-token rotation, password reset, and strict per-user `404` resource isolation.
- **AI & RAG:** `sentence-transformers/all-MiniLM-L6-v2` + per-course FAISS + PyMuPDF for PDF ingestion, automatic topic classification, grounded Study Partner Q&A, and quiz generation via Groq (`LLMProvider` abstraction).
- **Analytics, Recommendations & Planner:** Deterministic quiz grading, Bayesian/time-decayed topic mastery, 3-phase adaptive recommendations, and a unified cross-subject Global Study Timetable.
- **Safety principles:** LLM output is validated before storage; quiz scoring is deterministic code; retrieved documents are treated as untrusted; secrets live only in `.env`.
- **Approved environment:** Python 3.12.x + native PostgreSQL 15+ on Windows.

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
| `docs/DESIGN.md` | Authoritative frontend design specification (Paper Light & Graphite Dark) |
| `docs/MANUAL_TESTING_GUIDE.md` | Step-by-step manual functional testing guide |
| `docs/MANUAL_SECURITY_TESTING_GUIDE.md` | Manual authentication, isolation, and security verification guide |
| `docs/FINAL_ACCEPTANCE_REPORT.md` | Final real-account browser acceptance audit & mobile QA report |
| `docs/BUGS_AND_FIXES.md` | Historical bug & fix knowledge base (root causes, fixes, regression tests) |
| `docs/STAGING_DEPLOYMENT_READINESS.md` | Hosting evaluation, zero-cost Tailscale Funnel guide, and staging deployment runbook |
| `AGENTS.md` | Mandatory coding-agent operating rules and stop conditions |
| `CODE_QUALITY.md` | Mandatory code quality & maintainability standards |
| `CHANGELOG.md` / `PROJECT_ENGINEERING_LOG.md` | Release changelog and chronological engineering history |

## Quick start (full detail in `docs/10_DEV_GUIDE.md`)

Prerequisites: Python 3.12.x, native PostgreSQL 15+ (running service), Git.

### 1. First-time setup (fresh clone)
1. **Clone and create a virtual environment:**
   ```powershell
   git clone https://github.com/DivyankBaluni/IntelliLearn.git
   cd IntelliLearn
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install torch --index-url https://download.pytorch.org/whl/cpu
   pip install -r backend/requirements.txt -r backend/requirements-dev.txt
   ```
2. **Create local PostgreSQL databases** (`psql -U postgres`):
   ```sql
   CREATE USER intellilearn WITH PASSWORD 'choose-a-strong-password';
   CREATE DATABASE intellilearn OWNER intellilearn;
   CREATE DATABASE intellilearn_test OWNER intellilearn;
   ```
3. **Create `.env` from `.env.example`** (never commit `.env`):
   ```powershell
   copy .env.example .env
   ```
   Edit `.env` and set:
   - `DATABASE_URL` and `TEST_DATABASE_URL` with your PostgreSQL password
   - `JWT_SECRET_KEY` (generate: `.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(64))"`)
   - `LLM_PROVIDER=groq` and `LLM_MODEL=openai/gpt-oss-120b`
4. **Generate and persist a dedicated BYOK Fernet encryption secret** (never reuse `JWT_SECRET_KEY`, and never print or commit it):
   ```powershell
   $k = .\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   [Environment]::SetEnvironmentVariable("LLM_KEY_ENCRYPTION_SECRET", $k.Trim(), "User")
   Remove-Variable k
   ```
5. **Apply Alembic migrations** to your target database (`intellilearn_test` for local multi-user dev):
   ```powershell
   $env:ENVIRONMENT = "test"
   .\.venv\Scripts\alembic.exe -c backend/alembic.ini upgrade head
   ```
6. **Start IntelliLearn** with the one-command launcher:
   ```powershell
   .\scripts\run-local.ps1
   ```
7. **Configure your Groq API key:** Open `http://127.0.0.1:8010/`, register/sign in, open your profile menu, and click **Setup** to test and save your personal Groq API key.

### 2. Everyday usage
- **Start:** `.\scripts\run-local.ps1` (works from the repo root or any working directory).
- **URLs:** `http://127.0.0.1:8010/` (app) and `http://127.0.0.1:8010/docs-api` (Swagger).
- **Stop:** Press `Ctrl+C` in the terminal running `run-local.ps1`.
- **Restart:** Press `Ctrl+C`, then run `.\scripts\run-local.ps1` again.
- **Port conflict:** If port `8010` is occupied, `run-local.ps1` reports the owning PID and exact `Stop-Process -Id <PID> -Force` command, or you can run `.\scripts\run-local.ps1 -Port 8011`.

### 3. Environments
| Mode | Database | Auth | How it runs |
|---|---|---|---|
| **Local multi-user dev** | `TEST_DATABASE_URL` (`intellilearn_test`) | `jwt` | `.\scripts\run-local.ps1` (`ENVIRONMENT=test`, `AUTH_MODE=jwt`) |
| **Automated tests** | `TEST_DATABASE_URL` (`intellilearn_test`) | `single_user` / `jwt` | `pytest` from `backend/` |
| **Production / staging** | `DATABASE_URL` | `jwt` | `ENVIRONMENT=production`, `COOKIE_SECURE=true`, `validate_runtime()` enforced |

### 4. Troubleshooting
- **Database connection failed:** Verify the Windows PostgreSQL service is running and credentials in `.env` match your PostgreSQL user.
- **Schema / migration mismatch (`SchemaMismatchError`):** Startup refuses to run against an outdated schema (such as an unmigrated `0001_initial` database). Use `.\scripts\run-local.ps1` (targets `intellilearn_test`) or migrate your intended database with `alembic -c backend/alembic.ini upgrade head`.
- **Missing `.env` or `JWT_SECRET_KEY`:** Copy `.env.example` to `.env` and set a >= 32-character `JWT_SECRET_KEY`.
- **Missing `LLM_KEY_ENCRYPTION_SECRET`:** Generate and store a persistent Fernet key in your Windows User environment (Step 4 above) or `.env`.
- **Authentication mode mismatch:** Do not start bare `uvicorn` without `ENVIRONMENT=test` / `AUTH_MODE=jwt` if your `DATABASE_URL` points to an unmigrated legacy database; use `.\scripts\run-local.ps1`.

## For the coding agent (Google Antigravity)
Read `AGENTS.md` first, then `docs/11_DECISIONS_AND_RISKS.md` and `docs/09_ROADMAP_AND_TASKS.md`. D-02, D-03, D-09 and D-12 are approved. Only D-01 (real LLM provider), D-05 (dataset strategy) and D-10 (optional early ML work) remain open.

## Limitations (see `docs/06` section 12)
Single-student data cannot support generalisation claims; mastery is an estimate, not a certified skill level; no claim is made that the system improves learning outcomes.
