# IntelliLearn — Code Quality & Maintainability Standards

Mandatory rules for all code changes, complementing `AGENTS.md`, `docs/02_ARCHITECTURE.md` §7, and `docs/10_DEV_GUIDE.md` §6.

## A. Search Before Creating
- Inspect existing modules, classes, functions, schemas, and utilities before introducing new code.
- Search for equivalent functionality before writing a new helper or validator.
- Prefer extending an existing suitable implementation over duplicating it.

## B. Reusability
- Never duplicate business logic (`docs/02_ARCHITECTURE.md` §7 rule 5).
- Extract genuinely shared logic into reusable functions, classes, or services (e.g., `get_owned_course`, `get_owned_topic`, `PageOut`, `AppError`, `record_event`).
- Use shared configuration (`Settings`), exception handling (`core/errors.py`), validation, and database session utilities (`core/db.py`).
- Never copy the same logic across multiple routers or modules; use FastAPI dependency injection where appropriate.

## C. Modular Architecture
- Keep each module focused on a single clear responsibility per `docs/02_ARCHITECTURE.md` §6–9.
- Separate API routes (`router.py`), Pydantic contracts (`schemas.py`), business logic/transactions (`service.py`), and ORM models (`models.py`).
- Keep platform packages (`ai`, `rag`, `ml`) framework-agnostic (no FastAPI, router, or service imports).
- Avoid oversized files, god classes, multi-purpose functions, unnecessary abstractions, and empty placeholder modules.

## D. Replacement & Refactoring
- When improving existing functionality, modify or refactor the existing implementation in place rather than stacking a parallel implementation beside it.
- Before deleting old code, search all references and verify it is no longer required.
- Remove obsolete imports, functions, classes, and dependencies safely.
- Do not keep duplicate old and new implementations unless a documented migration requires temporary coexistence.
- Update all affected tests and documentation in the same change.

## E. Quality Checks & Final Reuse/Duplication Audit
- Run `ruff check .`, `ruff format --check .`, `mypy`, and relevant `pytest` suites after significant changes.
- Perform a **final code-reuse and duplication audit** on every completed task: verify no business logic, validation, ownership check, or helper was duplicated, dead code/unused imports are removed, and circular dependencies are absent.
- Never sacrifice readability or correctness merely to reduce line count.
- Do not refactor stable, unrelated code unnecessarily.

## F. Mandatory Pre-Task Checklist
Before starting any implementation task:
1. Inspect the existing implementation in the touched modules.
2. Identify reusable components already present in the codebase.
3. Identify any potential duplication risks.
4. Plan which existing files should be extended and which genuinely new files are needed.
5. Implement the smallest clean solution that satisfies the specification.
