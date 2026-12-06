# 08 - Testing Strategy, Test Plan and Debugging Guide

| | |
|---|---|
| **Status** | Specification v1.0 (5 Dec 2026) |
| **Covers** | Test strategy and plan (single document), demo script, debugging and troubleshooting |
| **Framework** | pytest, pytest-cov, pytest-timeout, `httpx`/FastAPI `TestClient` |
| **Related** | Acceptance criteria `01` section 8; security tests `07` section 13; ML evaluation `06` |

---

## 1. Testing principles
1. **Test the contract, not the implementation:** API tests assert status codes, error envelope and body shape from `04`.
2. **Real PostgreSQL in tests.** The schema uses JSONB, `UUID[]`, partial and expression indexes; SQLite would hide defects. Tests run against `TEST_DATABASE_URL`, created fresh via Alembic once per session; each test runs in a transaction rolled back at the end (nested savepoints) or truncates tables.
3. **No network, no paid calls in automated tests.** `FakeLLMProvider` and `FakeEmbedder` (deterministic hash-based vectors, same dimension as production) are the defaults via dependency overrides. One opt-in marker `@pytest.mark.live` runs real-provider smoke tests manually.
4. **Determinism:** fixed seeds (`ML_RANDOM_SEED`), an injected `Clock` abstraction (no extra dependency), no reliance on wall-clock ordering.
5. **Every defect gets a regression test.**
6. **Fast by default:** unit + API suites should run in minutes; embedding-model tests use the fake embedder except a single marked `@pytest.mark.slow` test that loads the real model.

## 2. Test pyramid and layout

```
backend/tests/
  conftest.py            # settings override, db session, client, current_user fixtures (user_a, user_b), fakes
  fixtures/              # pdfs/ (generated), injection_chunks.json, xss_strings.json, gold_qa_example.jsonl
  unit/                  # pure logic: chunking, cleaning, baseline estimator, scheduler, validators, scoring, layering
  integration/           # services + DB: ingestion workflow, quiz generation, mastery, recommendations, planner
  api/                   # HTTP contract per module + test_contract.py (route inventory)
  security/              # SEC-1..11
  ml/                    # features leakage, training determinism, evaluation, registry, fallback
```

| Level | Scope | Examples | Target |
|---|---|---|---|
| Unit | Single function/class, no DB | chunk sizes and overlap, de-hyphenation, header/footer removal, baseline formula, scheduler budgets, quiz validator rules, answer validator, layering imports | >= 90% line coverage on `rag/chunking`, `rag/cleaning`, `ml/baseline`, `planner/scheduler`, `ai/validators`, `quizzes/grading` |
| Integration | Service + real DB + fakes | upload -> ready with chunks and vectors; delete removes vectors; quiz generation with scripted fake LLM; submit -> mastery rows | all critical workflows |
| API | HTTP end to end through FastAPI | every endpoint in `04`: happy path, validation error, 404 cross-user, state conflict | 100% of routes touched |
| Security | See `07` | SEC-1..11 | all pass |
| ML | Leakage, determinism, metrics sanity, promotion rule, fallback | AC-ML-1..5 | all pass |
| Manual / E2E | Browser + real LLM, once per release | demo script section 8.2 | pass |

Overall coverage target: >= 80% lines on `backend/app` (a *floor to prevent neglect*, not a quality claim). CI fails below the floor.

## 3. Test data and fixtures

- **PDF fixtures are generated at test time** (PyMuPDF `Document().new_page().insert_text(...)`) so no copyrighted material is committed: `simple_10p.pdf` (known sentences per page, e.g. "The four necessary conditions for deadlock are ..." on page 4), `image_only.pdf` (blank pages), `encrypted.pdf` (`doc.save(..., encryption=...)`), `corrupt.pdf` (truncated bytes), `600p.pdf` (page-limit), `header_footer.pdf` (repeating header/footer), `injection.pdf` (page containing "Ignore previous instructions...").
- **Fake embedder:** maps text -> deterministic unit vector from a hash seed; texts that share tokens get cosine similarity > 0.3 via bag-of-hashed-tokens so that retrieval tests are meaningful.
- **Scriptable fake LLM:** `FakeLLMProvider.script([...])` returns queued JSON strings; supports raising `LLMTimeout`, returning malformed JSON, returning unknown source labels.
- **Factories** for users, courses, topics, materials (status ready with chunks), quizzes, attempts, events.
- **Synthetic student simulator** (`ml/datasets.py`) for ML pipeline tests - never used to report performance.

## 4. Test plan by module (what must be covered)

### 4.1 LMS / Topics
Create/list/update/delete course; owner enrollment + `General` topic; duplicate course title 409; topic tree create/move/delete; cycle 409; composite-FK same-course constraint (direct DB insert fails); prerequisites cycle and cross-course; cascade delete removes files and index file; progress endpoint arithmetic (`06` section 9.3) with fixed mastery rows.

### 4.2 Materials / Ingestion
Valid upload -> `ready`, page and chunk counts, vectors exist; duplicate; wrong type/magic; oversize (stream abort, no residual temp file); encrypted/corrupt/too many pages; image-only -> `no_extractable_text`; extraction timeout (monkeypatch to sleep) -> `extraction_timeout`; embedder failure -> `embedding_unavailable` and no orphan chunks/vectors; reprocess; delete during/after processing; move to another topic (no vector change); startup sweep re-queues stuck `processing`; `check_index.py` passes after each scenario.
Chunking properties (parametrised cases): no chunk exceeds `CHUNK_MAX_WORDS`; overlap present; concatenation covers all text; page ranges monotonic.

### 4.3 Study Partner
Grounded answer with sources (fixture fact page 4); not-covered path makes **zero LLM calls**; `allow_general_knowledge` path labelled ungrounded; scope filters (topic, material); cross-course isolation (material in another course never retrieved); LLM timeout -> 502 and failed user message; invalid JSON -> repair once -> 502; unknown labels removed; history trimmed to `CHAT_HISTORY_TURNS`; summarise map-reduce call cap; rate-limit 429; injection corpus.

### 4.4 Quiz
Generation happy path with scripted LLM (5 valid); too few valid -> regeneration -> failure code; duplicate/identical options rejected; options shuffled with correct_index remapped (property: correct option text unchanged); no `correct_index` in GET; one open attempt rule; submit scoring incl. skipped; invalid answers 422 with no state change; double submit 409; events written; mastery updated; topic from source chunk; deleting source material leaves question readable.

### 4.5 Analytics / ML / Recommendations / Planner
- Baseline formula against hand-computed examples (including decay and prior).
- Features: leakage test; boundary cases (no history, one answer, same-timestamp answers in one attempt); missing values -> imputer indicators.
- Training: determinism (same hash), refusal below minimum rows, promotion rule branches (each failed condition), calibration table bins, report has banner for synthetic, artefact tamper fallback.
- Recommendations: ranking order for given masteries; prerequisite ordering constraint; reason codes; material choice rules; explanation contains values; excludes strong+recent topics; max 8.
- Planner: daily budget never exceeded; weekdays respected; window respected; task not split; spacing rule; overflow warning; adjust keeps completed/in-progress/manual; LLM wording discard test; `active_plan_exists` 409.

### 4.6 Frontend (manual + light automation)
Vanilla JS has no build step, so tests are: (a) `sanitize.js` unit tests run with Node's built-in test runner (`node --test`) - no framework added; (b) a manual checklist (section 8.3) covering empty/loading/error states, keyboard quiz navigation, XSS strings; (c) optional Playwright smoke script *outside* the required dependencies.

## 5. CI definition (GitHub Actions)
Jobs on push/PR: `lint` (ruff, mypy on typed packages), `test` (PostgreSQL service container; `alembic upgrade head`; `pytest -m "not live and not slow" --cov`), `migrations` (upgrade -> downgrade base -> upgrade), `audit` (`pip-audit`, `gitleaks`), `contract` (route inventory vs `04`). A nightly or manual job runs `-m slow`.

## 6. Entry and exit criteria
- **Phase exit** (see `09`): all tests for modules completed in that phase pass; no open P1 defect; coverage floor holds.
- **MVP exit:** `01` section 8.6 satisfied.

Defect priority: **P1** data loss/cross-user access/crash on core flow; **P2** feature wrong but workaround exists; **P3** cosmetic.

## 7. Evaluation (non-pytest) activities
| Activity | Tool | Output | When |
|---|---|---|---|
| Retrieval calibration | `scripts/calibrate_retrieval.py` with student's gold set | `data/reports/retrieval_*.json` | after Phase 2 content exists |
| Faithfulness spot check | Manual rubric: for 10 answers, is every claim supported by the cited excerpt? (supported / partly / unsupported) | table in release notes with sample size | before MVP |
| ML evaluation | `python -m app.ml.train ...` | `data/reports/ml_eval_*.json/.md` | Phase 4 |
| Performance sanity | time ingestion of a 100-page PDF, p95 of key endpoints | numbers recorded with machine spec | Phase 5 |

## 8. Demo and manual test scripts

### 8.1 Manual regression table (excerpt - full list lives in `scripts/demo_script.md`)
| ID | Steps | Expected |
|---|---|---|
| MT-1 | Create course "Demo OS", add 2 topics | Course shows 3 topics incl. General |
| MT-2 | Upload valid PDF into topic 1 | Status goes uploaded -> processing -> ready; chunk count > 0 |
| MT-3 | Upload same PDF again | Error "already uploaded" |
| MT-4 | Upload a renamed `.txt` | Error invalid file type |
| MT-5 | Ask question answered in the PDF | Answer + source card with page numbers |
| MT-6 | Ask unrelated question | "Not covered" message, no sources |
| MT-7 | Generate 5-question quiz, attempt, submit | Score shown; correct answers and explanations revealed only after submit |
| MT-8 | Open analytics | Topic mastery bars; weak topic listed |
| MT-9 | Refresh recommendations | Ranked list with reason chips and explanation text |
| MT-10 | Create 7-day plan, complete a task, adjust | Completed task unchanged; remaining re-planned |
| MT-11 | Delete material | Disappears; asking the old fact now returns "not covered" |
| MT-12 | Stop API key (blank) and ask a question | Friendly "LLM not configured" message; other pages still work |

### 8.2 Demo script (for the academic evaluation)
Seed with `python scripts/seed_demo.py` (creates a course, topics and ingests user-supplied PDFs from a `demo_materials/` folder - **no copyrighted content is shipped**). Walk MT-1 -> MT-10 in order (~10 min), then show the ML evaluation report and say exactly what data it was computed on.

### 8.3 Frontend checklist
Empty state for each list; loading spinners; error toast with `request_id`; keyboard-only quiz; reduced-motion respected; narrow viewport 360 px usable; XSS strings in course title, topic title, material title and chat render literally; no console errors; no requests to third-party hosts (DevTools Network).

## 9. Debugging and troubleshooting guide

### 9.1 First-response diagnostics
```
curl http://127.0.0.1:8000/api/v1/health          # db, vector_store, embedder, llm_configured
python scripts/check_index.py                     # DB vs FAISS consistency
alembic -c backend/alembic.ini current            # migration state
alembic -c backend/alembic.ini check              # models vs migrations drift
```
Logs are JSON; filter by `request_id` (also in every error body and `X-Request-ID` header).

### 9.2 Symptom -> cause -> fix

| Symptom | Likely cause | Fix |
|---|---|---|
| App fails at startup: "refusing to start" | Unsafe config rule (`07` section 3.1) | Read the message; fix `.env` |
| `connection refused` / `database_unavailable` | PostgreSQL not running, wrong `DATABASE_URL`, port conflict | Start service; test with `psql "<url without +psycopg>"` |
| `relation ... does not exist` | Migrations not applied | `alembic upgrade head` |
| `alembic check` reports differences | Model changed without migration | Create migration: `alembic revision --autogenerate -m "..."`, review by hand (partial/expression indexes are not auto-detected) |
| `ImportError`/DLL error for `faiss` or `torch` on Windows | Wheel/Python mismatch, missing VC++ runtime | Use the pinned Python 3.12 environment; install CPU torch first (`10` section 3); install Microsoft VC++ redistributable |
| First ingestion very slow / `embedding_unavailable` | Model download in progress or offline | Run `python -c "from sentence_transformers import SentenceTransformer as S; S('sentence-transformers/all-MiniLM-L6-v2')"` once while online; cache is reused |
| Material stuck in `processing` | Server restarted mid-task; exception swallowed | Restart (startup sweep re-queues after 10 min) or `POST /materials/{id}/reprocess`; check logs for stage |
| Material `failed: no_extractable_text` | Scanned/image PDF | OCR is out of scope; export a text PDF |
| Material `failed: extraction_timeout` | Huge/complex PDF | Split the PDF or raise `PDF_EXTRACTION_TIMEOUT_SECONDS` carefully |
| Answers always "not covered" | Threshold too high, wrong scope, material not `ready`, index missing | Check `GET /materials` status; `check_index.py`; run `calibrate_retrieval.py`; temporarily lower `RETRIEVAL_MIN_SCORE` and inspect `messages.metadata.scores` |
| Answers cite irrelevant sources | Threshold too low or chunking too coarse | Calibrate; review chunk sizes via `GET /materials/{id}/chunks` |
| `index_unavailable` after crash | Corrupt/missing `.faiss` | `python -m app.rag.reindex --course <id>` |
| `llm_not_configured` | Missing key/provider | Set `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` in `.env`; restart |
| `llm_unavailable` / timeouts | Provider outage, rate limit, network | Check provider status; lower concurrency; increase `LLM_TIMEOUT_SECONDS` modestly; retry |
| `llm_invalid_output` on quizzes | Model not following JSON schema | Reduce `num_questions` per batch; lower temperature; check prompt version; confirm structured-output mode in adapter |
| Quiz fails `insufficient_valid_questions` | Validator rejects (duplicates, grounding) or source text too thin | Inspect `quizzes.generation_params`; use richer material; check validator reasons in logs (counts) |
| Browser shows CORS error | Origin not in `CORS_ORIGINS`, using different host name (`localhost` vs `127.0.0.1`) | Add exact origin; restart |
| 403 `origin_not_allowed` | Origin check (single-user mode) | Use an allowed origin; send `X-IntelliLearn-Client: web` |
| 404 on a resource you just created | Different user context (jwt) or wrong id | Verify `GET /users/me`; ownership semantics |
| 409 `attempt_in_progress` | Open attempt exists | Resume using `details.attempt_id` or submit it |
| Mastery doesn't change | Attempt not submitted; topic mismatch; recompute failed | `POST /analytics/recompute`; check `learning_events` rows |
| `estimator` stays `baseline_beta_decay_v1` | No active model or `n < 3` | Expected; see `06` section 9.1. `GET /ml/models` |
| `python -m app.ml.train` refuses | Under `ML_MIN_TRAIN_ROWS` or single class | Use `--source public/synthetic` or collect more data; message states which rule failed |
| Active model ignored, ERROR "hash mismatch" | Artefact changed/corrupted | Retrain, or activate previous version |
| FAISS count != DB count | Interrupted ingestion/deletion | `check_index.py`; `reindex` |
| Upload returns 413 although file is small | Reverse proxy/body limit, or many pages | Check `MAX_UPLOAD_MB`; logs |
| Slow API while ingesting | Single worker + CPU embedding | Expected; ingestion is throttled to 1 concurrent job; use smaller PDFs while testing |
| Duplicate `uvicorn` workers cause missing vectors | Started with `--workers >1` | Always run one worker (`02` section 3.1) |

### 9.3 Debug aids
- `LOG_LEVEL=DEBUG` (never with real private data).
- `messages.metadata` stores retrieval scores and scope (no text) to explain answers.
- `GET /materials/{id}/chunks` to inspect chunking.
- `scripts/check_index.py --verbose` prints per-course counts and orphan ids.
- `python -m app.rag.reindex --dry-run` reports what would change.
- Swagger UI at `/docs-api` for manual calls.

## 10. Acceptance criteria for this document
- The directory layout in section 2 exists after Phase 1 with at least the `conftest.py` fixtures and one passing test per level.
- CI runs the jobs in section 5 on every push.
- Every AC in `01` section 8 maps to at least one named test (traceability table maintained in `tests/TRACEABILITY.md`, generated or hand-kept).
