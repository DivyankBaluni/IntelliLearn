# IntelliLearn: rules for the coding agent

The specification in `docs/` is the single source of truth. This file adds working rules, not design.

## Before any work
1. Read `docs/11_DECISIONS_AND_RISKS.md`, `docs/02_ARCHITECTURE.md`, `docs/09_ROADMAP_AND_TASKS.md`.
2. Before each task, read the sections it touches: schema `docs/03_DATABASE.md`, endpoints `docs/04_API_SPECIFICATION.md`, AI `docs/05_AI_LLM_RAG_AGENTS.md`, ML `docs/06_ML_ENGINE.md`, security `docs/07_SECURITY.md`, tests `docs/08_TESTING_AND_DEBUGGING.md`, frontend design `docs/DESIGN.md`.
3. `docs/DESIGN.md` is authoritative for frontend design: every frontend task must follow its tokens, navigation, and interaction standards (deviations require explicit approval, and substantial UI changes must be visually verified with screenshots in both light and dark themes, on desktop and mobile).
4. Follow `CODE_QUALITY.md` (mandatory for every code change): inspect existing files before writing, reuse existing functionality, and avoid duplication. Do not overwrite work you have not read.

## Working loop
- Do **one task** from `docs/09_ROADMAP_AND_TASKS.md` §4 at a time, in dependency order. P0 before P1. Never start deferred/future scope.
- State a short plan, implement, write the listed tests, run them, show real output, then stop for review.
- Every task completion MUST update both `backend/tests/TRACEABILITY.md` and `PROJECT_ENGINEERING_LOG.md` (mandatory for every meaningful implementation task).
- Every future confirmed bug and its verified fix MUST be recorded in `docs/BUGS_AND_FIXES.md` (do not duplicate full bug records in `PROJECT_ENGINEERING_LOG.md`).
- Task completion reports must mention any code reuse, refactoring, replacement, or newly introduced technical debt.
- Commit message starts with the task ID.

## Hard rules
- Modular monolith; layout and module dependencies exactly as `docs/02_ARCHITECTURE.md` §5–7.
- No React, Next.js, Bootstrap, Tailwind, Celery, Redis, microservices or agent frameworks. Use Python 3.12.x and native PostgreSQL 15+ as approved. Collaboration is future scope; do not implement it in MVP.
- Table, column, endpoint, error-code and variable names exactly as specified.
- Every query scoped to the current user; foreign resources return 404.
- Never send answer keys before submission.
- LLM output is validated before storage; document text is untrusted data.
- No secrets in code, frontend, logs or Git. Never read or print `.env` values.
- No empty placeholder modules, duplicated business logic or hardcoded user data.
- Never invent dataset results, metrics, benchmarks or test outcomes. Synthetic data is for pipeline tests only; never present synthetic metrics as real model performance. Verify dataset licence and domain fit before training/reporting.
- Never weaken a test or an acceptance criterion to make it pass.
- No claims that the product improves learning.

## Stop and ask when
- the specification is contradictory, silent on an architectural point, or technically impossible (describe the problem and propose an alternative; change nothing yet);
- a new dependency, table, column or endpoint seems necessary;
- an open decision (`docs/11_DECISIONS_AND_RISKS.md` §3.2) blocks the task;
- an action is destructive or irreversible, or involves spending money;
- a schedule checkpoint in `docs/09_ROADMAP_AND_TASKS.md` §2 or §7 is missed.

Approved changes (including any architecture changes) require documented justification and update the authoritative document in the same commit.

## Done means
`docs/08_TESTING_AND_DEBUGGING.md` §6.


## Approved project decisions
- Python: 3.12.x. Do not silently downgrade; raise a blocker if a required Windows wheel is unavailable.
- Database: native PostgreSQL 15+ on Windows.
- MVP: single-user; collaboration is explicitly deferred.
- Academic submission: working code, live demo, and report.
- Remaining decisions: D-01 LLM provider, D-05 verified ML dataset strategy, D-10 optional early ML work. Ask before committing to any of these.

## Priority and checkpoint discipline
- Deliver all P0 requirements before P1. P1 is optional until every P0 acceptance criterion passes.
- At each G1-G5 checkpoint, show the exact tests run and their real output, list incomplete acceptance criteria, and wait for review before moving on.
- If the schedule slips, apply the cut order in `docs/09_ROADMAP_AND_TASKS.md`; do not weaken security, data integrity, validation, or honest ML reporting.
