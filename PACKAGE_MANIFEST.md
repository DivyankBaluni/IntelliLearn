# IntelliLearn Specification v1.1 — package manifest

## Source and merge policy
- Baseline: High-effort specification ZIP (`intellilearn-spec(divyankbaluni1317).zip`). Its product requirements, architecture, schema, API, AI/RAG, ML, security, tests, and delivery tasks are retained as the authoritative design.
- Selected Medium improvements: root `AGENTS.md`; explicit P0/P1 implementation discipline; agent stop conditions; Python/dependency setup guardrails; PyMuPDF licence review; dataset licence/domain-fit warning; checkpoint reporting.
- Excluded: Medium's alternate schema/API/architecture where they conflict with High; its additional future tables are not pulled into the MVP schema.

## Approved decisions applied
| Decision | Value |
|---|---|
| Python | 3.12.x |
| PostgreSQL | Native PostgreSQL 15+ on Windows |
| Collaboration | Deferred beyond MVP; single-user MVP |
| Academic submission | Working code + live demo + report |

## Remaining open decisions
- D-01: real LLM provider/model, pricing, and data-retention policy.
- D-05: verified public dataset/licence and suitability; otherwise baseline-only claims with synthetic pipeline tests.
- D-10: optional early offline ML work, only with student approval.

## Validation performed
The package was checked for: Markdown local-path references (none broken), 55 unique API endpoint IDs, 21 schema tables, all 50 `.env.example` variables represented in the setup guide, stale Python 3.11/Docker setup instructions removed, and approved decisions propagated. The exam calendar was reconciled to include 15 Dec as a no-development day; this reduces the Phase 2 capacity to 10 hours and increases the estimated pre-MVP capacity gap to about 9 hours. See `docs/11_DECISIONS_AND_RISKS.md` §7 for the recorded results.

This package is an implementation specification, not application code. It does not claim that dependencies have been installed, tests have run, an LLM provider has been selected, or an ML model has been trained.
