# 06 - ML Architecture, Evaluation Strategy, Recommendation Engine and Study Planner Logic

| | |
|---|---|
| **Status** | Specification v1.0 (5 Dec 2026) |
| **Covers** | Problem framing, features, data requirements and provenance, training, baselines, evaluation, model persistence, prediction tracking, runtime inference, mastery estimation, course progress, recommendation ranking, deterministic planner |
| **Code location** | `backend/app/ml/*` (platform, no FastAPI imports); consumers: `analytics`, `recommendations`, `planner`, `ml_registry` |
| **Tables** | `ml_model_versions`, `ml_predictions`, `topic_mastery`, `recommendations` (see `03`) |
| **Honesty rule** | No metric, dataset size, improvement or "accuracy" figure is written anywhere in the documentation or UI unless produced by `ml/evaluate.py` from a named dataset. This document contains **no results**. |

---

## 1. Purpose and scope

The ML engine's primary contribution is **performance prediction used for topic-mastery estimation**: given a student's history, estimate the probability that they answer a question on a topic correctly. It is genuine (trained on data, evaluated against baselines on held-out data, versioned, tracked) and independent of the LLM.

Optional components from the brief, with decisions:

| Component | MVP decision |
|---|---|
| Performance / mastery prediction | **Build** (this document) |
| Recommendation ranking | **Build** as a transparent, deterministic scoring function using mastery outputs (section 10). A *learned* ranker is **not** built: there is no interaction data to learn from |
| Topic classification (assign chunks/materials to topics) | **Defer** (stretch; would need labelled data and does not feed the primary workflow). Listed in `09` future roadmap |

## 2. Problem framing

- **Unit of prediction:** one answered question `(user u, topic t, attempt a, question q)`.
- **Label:** `y = 1` if the answer was correct (`attempt_answers.is_correct`), skipped = incorrect.
- **Output:** `p = P(y=1 | features)`.
- **Mastery (definition used everywhere):** `mastery(u, t, now)` = predicted probability of a correct answer to a *medium-difficulty* question on topic `t` asked *now* ("mastery probe"). With the baseline estimator it is the decayed Beta posterior mean (section 3).
- **Cold start:** with no data for a topic, mastery equals the prior mean (0.5 with Beta(1,1)) and `confidence = 0`; the UI labels such topics `unassessed`.

## 3. Baseline estimator (always available, deterministic)

`ml/baseline.py` (pure functions, unit-tested):

```
for each prior answer i in topic t:   c_i in {0,1},  age_i = days between answer i and "as_of"
    w_i = 0.5 ** (age_i / MASTERY_HALF_LIFE_DAYS)
mastery = (alpha0 + sum(w_i * c_i)) / (alpha0 + beta0 + sum(w_i))        # alpha0=MASTERY_PRIOR_ALPHA, beta0=MASTERY_PRIOR_BETA
confidence = n / (n + MASTERY_MIN_ATTEMPTS_CONFIDENT)                     # n = number of answers (unweighted)
```
Interpretation: a recency-weighted, prior-smoothed accuracy. It is also the **strongest non-ML competitor** in the comparison (baseline B2 below). Hyperparameters (half-life, prior) are configuration; they are not claimed optimal.

## 4. Feature engineering (`ml/features.py`)

`FEATURE_SCHEMA_VERSION = "v1"`. Two feature sets:

| Set | Use | Features |
|---|---|---|
| `core_v1` | portable across data sources (app data, public datasets, synthetic) | F1-F8 |
| `extended_v1` | only when trained on app data that has engagement events | F1-F12 |

| # | Feature | Definition (all computed **as of the attempt's `started_at`** - see leakage rule) |
|---|---|---|
| F1 | `topic_prior_attempts` | count of earlier answers by the user in this topic |
| F2 | `topic_prior_accuracy_s` | `(correct + a0) / (n + a0 + b0)` smoothed accuracy (a0=b0=1) |
| F3 | `topic_recent_accuracy_s` | smoothed accuracy of the last 5 earlier answers in topic (falls back to F7 when none) |
| F4 | `topic_decayed_mastery` | baseline estimator value (section 3) as of cutoff |
| F5 | `days_since_topic_attempt` | days since most recent earlier answer in topic, capped at 60; 60 if none |
| F6 | `topic_never_attempted` | 1 if no earlier answer in topic else 0 |
| F7 | `user_prior_accuracy_s` | smoothed accuracy over all of the user's earlier answers (all topics) |
| F8 | `question_difficulty` | 0 easy, 1 medium, 2 hard (label from generation; **not validated ground truth**) |
| F9 | `topic_median_time_s` | median `time_taken_seconds` of earlier topic answers (missing -> imputed + indicator) |
| F10 | `topic_events_7d` | count of `material_viewed` + `question_asked` events in topic in the 7 days before cutoff |
| F11 | `days_since_topic_event` | days since last such event, capped at 60 |
| F12 | `prereq_mean_mastery` | mean baseline mastery of the topic's prerequisites as of cutoff (missing when none -> imputed + indicator) |

**Leakage rule (critical):** all answers of one attempt share one cutoff - the attempt's `started_at`. Features use only answers from attempts with `submitted_at < cutoff` and events with `occurred_at < cutoff`. No feature may use anything from the same attempt, from later attempts, or the label. `tests/ml/test_features_leakage.py` shuffles and truncates future data and asserts feature vectors are unchanged.

Preprocessing is part of the scikit-learn `Pipeline` (imputer with missing indicators, `StandardScaler` for LR) so training and inference are identical and artefacts are self-contained.

## 5. Data requirements and provenance

### 5.1 Minimum requirements to train/promote
- >= `ML_MIN_TRAIN_ROWS` (default 300) answered-question rows, **both classes** present with >= 50 rows of the minority class, >= 2 topics. Below this the CLI exits with a message and registers nothing as active.
- Temporal ordering must be available (`answered_at`/attempt timestamps).

### 5.2 Sources (each model records its `dataset_source`)

| Source | What it is | Allowed use | Disallowed use |
|---|---|---|---|
| `real_app_data` | The student's own quiz history in the app | Evaluation of runtime behaviour; training the `extended_v1` model **if** the minimum is reached | Generalisation claims about "students" (n=1 user) |
| `public_dataset` | An open student-response dataset mapped to `core_v1` (candidates: ASSISTments skill-builder, EdNet KT1 - **availability, licence and schema to be verified by the student before use; decision D-05**) | Training and independent evaluation of the ML methodology on many users | Claims that it is validated on IntelliLearn users |
| `synthetic` | Output of `ml/datasets.py::simulate_students` (IRT-like ability + learning + forgetting, documented parameters, seeded) | Unit tests, pipeline smoke tests, sanity checks (e.g. more practice -> higher predicted mastery) | **Any reported performance claim.** Every report on synthetic data carries a banner "SYNTHETIC - pipeline validation only" and a model trained only on it is registered `is_active=false` |
| `mixed` | public/synthetic pretraining + app fine-tune is **not** performed in MVP; reserved value | - | - |

### 5.3 Realistic data situation (stated, not hidden)
By 21 Dec 2026 a single student will not have produced 300 labelled answers of their own. Therefore:
1. The runtime estimator for the student's topics is the baseline estimator unless a model trained on `public_dataset` is promoted.
2. A promoted public-data model is disclosed in the API (`estimator="ml_model"`, `model_version` with `dataset_source="public_dataset"`) and its predictions are logged in `ml_predictions` with realised outcomes, so its behaviour **on the student's real data** can be measured later (`ml/evaluate.py --source app --model <version>`), without fabricating anything now.
3. If the public-dataset path is rejected (D-05) the project still satisfies "genuine ML" through the full pipeline demonstrated on `synthetic` data **plus** honest app-data evaluation of baselines; the report must say the learned model is not validated on real students.

## 6. Training methodology (`ml/train.py`, CLI only)

```
python -m app.ml.train --source {app|public|synthetic} --feature-set {core|extended}
                       [--dataset-path PATH] [--seed 42] [--no-promote]
```

1. **Load** rows via `datasets.py` into a pandas DataFrame with columns: `user_id, topic_id, answered_at, attempt_started_at, correct, + raw inputs`.
2. **Build features** with `features.py` (same code path as inference).
3. **Split** (protocols; choose automatically, report which was used):
   - **P-T temporal:** order by time; first 70% train, next 15% validation, last 15% test.
   - **P-G grouped:** if >= 20 distinct users: users are split 70/15/15 so that no user appears in two splits, and within each user features are still strictly historical.
   Never random row-level shuffling (it leaks the future and inflates metrics).
4. **Candidates** (all in `Pipeline(imputer -> [scaler] -> estimator)`, `random_state=ML_RANDOM_SEED`):

   | Model | Hyper-parameter grid (validation-selected) |
   |---|---|
   | Logistic Regression | `C in {0.1, 1, 10}`, L2, `max_iter=1000` |
   | Decision Tree | `max_depth in {3, 4, 5}`, `min_samples_leaf in {20, 50}` |
   | Random Forest | `n_estimators=200`, `max_depth in {4, 6, 8}`, `min_samples_leaf in {10, 20}` |

5. **Baselines** (no fitting on validation/test):
   - **B0** constant = mean of training labels.
   - **B1** `topic_prior_accuracy_s` (F2) used as the probability.
   - **B2** `topic_decayed_mastery` (F4) used as the probability.
6. **Select** the best candidate per algorithm on validation log-loss; then the best algorithm overall.
7. **Optional calibration:** sigmoid calibration only if validation rows >= 200; recorded in `hyperparameters`.
8. **Evaluate once** on the test split (section 7).
9. **Persist** artefact + register (section 8). Seeds, library versions (`sklearn`, `numpy`, `pandas`), git commit and dataset description are stored.

## 7. Evaluation (`ml/evaluate.py`)

| Metric | Why | Notes |
|---|---|---|
| **Log-loss** (primary) | Probabilistic quality; mastery is a probability | Lower is better |
| Brier score | Calibration + sharpness | |
| ROC-AUC | Ranking ability | Reported as `null` if test labels have one class |
| Accuracy @ 0.5 and class balance | Familiar; misleading alone | Reported next to majority-class accuracy |
| Calibration: reliability table (10 equal-frequency bins) and ECE | Mastery must be interpretable as a probability | Bins with < 20 rows flagged |
| Paired bootstrap (1000 resamples, seeded) of `logloss(best baseline) - logloss(model)` with 95% interval | Whether any gain is distinguishable from noise | With small test sets the interval will be wide - reported as is |
| Per-topic and per-difficulty breakdown | Detect failure pockets | Only where >= 30 rows |

**Report artefact:** `data/reports/ml_eval_<version>.json` (+ a Markdown rendering `.md`) containing: dataset source and description, split protocol, row counts per split, class balance, every metric for every baseline and candidate, the interval, library versions, seed, git commit, and a mandatory `limitations` list. Generated by code only.

**Promotion rule (`registry.py::decide_promotion`)** - a version becomes `is_active=true` only if **all** hold:
1. Dataset minimum met (section 5.1) and `dataset_source != 'synthetic'`.
2. Test log-loss better than the **best baseline's** test log-loss by at least `ML_PROMOTION_MIN_LOGLOSS_GAIN`.
3. The bootstrap 95% interval of the improvement excludes 0.
4. Expected calibration error is not worse than the best baseline's by more than 0.02 (sanity bound; value is a configurable constant, not a validated claim).
5. `feature_schema_version` matches the code and the artefact hash verifies.
Otherwise it is registered `is_active=false` with the failed conditions in `metrics.promotion_notes`. Rolling back = set a previous version active (CLI `python -m app.ml.registry activate <version>`); at most one active per `model_name` (DB constraint).

## 8. Model persistence and registry (`ml/registry.py`)

- Artefact: `data/models/<version>.joblib` containing `{pipeline, feature_names, feature_set, schema_version, trained_at, sklearn_version}`.
- `artifact_sha256` stored in `ml_model_versions`; verified at load; mismatch -> refuse to load, log ERROR, fall back to baseline.
- Version string: `performance_predictor-<UTC yyyymmddHHMM>-<8 char hash of artefact>`.
- Security: `joblib` loads pickles - **only load artefacts from `data/models/` created by this project**; never from uploads or user input (see `07`).
- API exposure: read-only (`ML-1`, `ML-2`).

## 9. Runtime inference, mastery computation and course progress

### 9.1 `MasteryWorkflow` (called after `QZ-8` and by `AN-5`)
```
for topic in topics touched (or all topics for AN-5):
    n, c, last = counts from attempt_answers
    base = baseline.mastery(history, as_of=now)
    if active ML model exists and feature set computable and n >= 3:
        p = predictor.predict_probe(user, topic, as_of=now)    # medium difficulty, current features
        mastery, estimator, model_version = p, "ml_model", active.id
        log ml_predictions(purpose="mastery_probe", features=...)
    else:
        mastery, estimator, model_version = base, "baseline_beta_decay_v1", None
    confidence = n / (n + MASTERY_MIN_ATTEMPTS_CONFIDENT)
    upsert topic_mastery
```
Any predictor failure (missing artefact, schema mismatch, exception) logs a WARNING and uses the baseline; it never fails the request.

### 9.2 Outcome tracking
At `QZ-8`, for each answered question the predictor computes `p_before` using features as of the attempt's `started_at` (not influenced by this attempt) and stores an `ml_predictions` row (`purpose="question_outcome"`, `attempt_answer_id` set). This is what makes later real-data evaluation possible.

### 9.3 Course progress (`CRS-6`)
```
eligible_topics   = topics with >= 1 ready material
topics_mastered   = eligible topics with mastery >= MASTERY_WEAK_THRESHOLD and attempts_count >= MASTERY_MIN_ATTEMPTS_CONFIDENT
topics_unassessed = eligible topics with attempts_count = 0
overall_percent   = 100 * topics_mastered / len(eligible_topics)   (0 when no eligible topics)
```
`materials_ready/total` and `tasks_completed/total` are reported alongside but do **not** enter `overall_percent`. The progress figure measures *estimated mastery coverage*, not learning improvement.

## 10. Recommendation engine (`recommendations/service.py`, deterministic)

Inputs per eligible topic: `mastery, confidence, attempts_count, last_activity_at` (last answer or study event), prerequisites, ready materials, `course.target_date`.

**Priority score**
```
staleness = 1.0 if no activity else min(days_since_activity / 30, 1.0)
priority  = 0.55 * (1 - mastery) + 0.20 * (1 - confidence) + 0.25 * staleness
```
Weights live in `recommendations/weights.py` (documented constants, unit-tested; **not tuned or validated** - changing them requires updating tests). Strong, recently practised topics (`mastery >= strong` and `staleness < 0.7`) are excluded.

**Ordering constraint:** after sorting by `priority` descending, enforce prerequisite order: if topic `B` has a prerequisite `A` that is `weak` or `unassessed` and `A` is also in the list, `A` is moved to immediately before the first topic that depends on it. Ties break by topic `position`, then title.

**Type selection**

| Condition | `rec_type` |
|---|---|
| `attempts_count = 0` | `assess_topic` (take a practice quiz; material suggested) |
| `mastery < weak` | `review_topic` + `material_id` |
| `weak <= mastery < strong` | `practice_quiz` |
| `mastery >= strong` and stale >= 21 days | `review_topic` (spaced review) |

**Material choice (deterministic):** (1) the material whose chunks were cited by questions the user answered *incorrectly* in this topic in the last 30 days (most citations first), else (2) least recently viewed ready material, else (3) most recently uploaded.

**Reason codes:** `LOW_MASTERY` (attempts>0 and mastery<weak), `NOT_ASSESSED`, `LOW_CONFIDENCE` (attempts>0 and confidence<0.4), `STALE` (>= 14 days inactive), `PREREQ_WEAK` (a prerequisite is weak/unassessed), `DEADLINE_NEAR` (course target within 14 days), `RECENT_DECLINE` (>= 6 answers and last-3 accuracy at least 0.20 below earlier accuracy).

**Explanation (template, not LLM):**
`"{topic}: estimated mastery {mastery:.2f} (weak below {weak:.2f}) from {n} answered questions; last practised {days} days ago. {prereq_sentence}Suggested: {action}."`
Limit 8 recommendations per refresh. `score_components` stores each weighted term for audit.

## 11. Study planner scheduling (`planner/scheduler.py`, deterministic)

Inputs: `start_date, end_date, today, study_weekdays, daily_minutes`, ordered topic list (recommendation ranks; if none exist a refresh runs first), per-topic status.

**Task templates per topic status**

| Status | Tasks (type, minutes) |
|---|---|
| unassessed | `read` 40 (chosen material), `quiz` 15 |
| weak | `read` 40, `review` 25, `quiz` 15 |
| developing | `review` 25, `quiz` 15 |
| strong and stale | `quiz` 15 |

**Algorithm**
1. `days = [d in [max(start, today) .. end] if weekday(d) in study_weekdays]`; empty -> 422 `no_study_days`.
2. Build the ordered task queue: topics in recommendation order (prerequisite constraint honoured); within a topic `read -> review -> quiz`.
3. For each day, fill sequentially until `daily_minutes` would be exceeded; **tasks are never split and never exceed the daily budget** (a template task larger than `daily_minutes` is capped at `daily_minutes`).
4. A topic's `quiz` task is scheduled at least one study day after its `read` task when days allow (spacing), otherwise the same day.
5. Tasks that do not fit before `end_date` are not created; the response includes `warnings:[{code:"insufficient_time", dropped_tasks:n, topics:[...]}]`.
6. Optional LLM wording (`use_llm_wording=true`): one call whose output is restricted to `title`/`description` per existing `task_id` (see `05` section 4.3). Dates, ordering, types, minutes and membership are never taken from the LLM.

**Adjust (`PLN-6`)** with `today`: keep `completed`, `skipped`, `in_progress` and manual tasks; delete `pending` generated tasks (including overdue ones); refresh recommendations; reschedule into remaining days with capacity reduced by the minutes of kept tasks per day. Writes `study_plan_adjusted` event. Completed tasks are byte-for-byte unchanged (AC-PLN-3).

## 12. Limitations (must be reproduced in reports and the README)
1. Single-student data cannot support generalisation claims; evaluations on `real_app_data` describe one person.
2. Quiz difficulty labels are LLM-assigned and unvalidated; F8 inherits that noise.
3. Questions are generated and unvalidated psychometrically; "correct" measures performance on *these* questions, not true understanding.
4. Public-dataset models face domain shift (different question style, feature availability); predictions on app data are monitored, not assumed accurate.
5. Mastery is a probability estimate, not a certified skill level; no claim is made that using the system improves learning outcomes. Any such claim would require a controlled study that is out of scope.
6. Forgetting is modelled only through recency weighting/half-life; no per-student fitting.

## 13. Acceptance criteria
See AC-ML-1..5, AC-AN-1..2, AC-REC-1..2, AC-PLN-1..3 in `01` section 8. Additionally:
- `python -m app.ml.train --source synthetic` completes end-to-end offline, writes an eval report with the SYNTHETIC banner and registers an **inactive** version.
- Training twice with identical inputs produces identical artefact hashes.
- Deleting the active artefact file makes mastery fall back to baseline without request failures (test).
