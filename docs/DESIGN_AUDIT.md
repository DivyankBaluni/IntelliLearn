# IntelliLearn - Audit of the proposed `DESIGN.md` (v1.0) and hand-off notes for `docs/DESIGN.md` (v2.0)

Status: audit and hand-off for the independent challenge. **Nothing here is approved.** No application code was changed; no UI was built or rendered, so no screenshot-based claim is made.

Sources read: the canonical specification ZIP (v1.1; documents `01`-`11`, `AGENTS.md`, `PACKAGE_MANIFEST.md`, `.env.example`), the proposed `DESIGN.md`, and the audit brief. Contrast figures were computed with a script (WCAG 2.1 relative luminance), not estimated.

## 1. Audit of the proposed DESIGN.md

### 1.1 Sound (kept, usually reworded)
- Correct product framing (personal workspace, not marketplace/dashboard) and the rule "never display data the API does not supply"; progressive exposure of navigation.
- System font stack, no CDNs, no frameworks; weights 400/500/600; sentence case; tabular numerals; 4 px spacing scale; nested radii; hairline-based structure; modals instead of `window.confirm`; `prefers-reduced-motion`; no gradients/glow/emoji; static skeletons.
- The three-mode theme (system/light/dark) and a persisted choice; the concept of a pre-paint step.
- A single accent and a restrained semantic palette; the idea of a status mark paired with a label.

### 1.2 Weak or wrong (changed)
| # | Finding | Evidence | Change in v2.0 |
|---|---|---|---|
| 1 | **Duplicated subject navigation** (sidebar "Current subject" *and* main-column tabs) and a global sidebar whose only item is "My Subjects" | Proposal sections 6 and 12 | Sidebar = workspace switcher (My subjects + the learner's subjects); subject sections exist **once**, in the top bar (DESIGN 4.2, 5) |
| 2 | **Contrast table incomplete and partly failing.** Listed pairs were correct, but real pairings fail: light `--warn` on `--bg-raised` 3.99:1; light `--success` on sidebar 4.37:1; dark `--text-muted` on `--bg-raised` 4.36:1. `--border-strong` is ~1.45:1 (light) / ~1.68:1 (dark) - fails the 3:1 non-text rule for input outlines; there is no input-border token at all | Computed from the proposal's own hex values | New palette; 38 text and non-text pairs all verified in both themes (DESIGN 6.1-6.2); new `--border-control` |
| 3 | System-theme mode depended on a JavaScript pre-paint script | Proposal section 3 | CSS-first: `prefers-color-scheme` handles *system* with no JS; the external script only applies an explicit choice (DESIGN 7) |
| 4 | **Phase mismatch for the upload UI.** The proposal puts an upload panel in Phase 1, but ingestion is T-204 and the upload UI T-208 in the roadmap, so Phase-1 uploads would stay `uploaded` forever | `09` T-107/T-109/T-204/T-208 | Materials section exposed when processing exists (U-2); full processing states designed |
| 5 | **Threshold lines in charts** need values the API does not expose; `overall_percent` shown as a bare figure would read as "course completion" | `04` AN-*, `06` 9.3 | No threshold lines; "on track / not assessed" counts instead of a percentage (DESIGN 15.2) |
| 6 | **Blanket "zero looping animation"** conflicts with showing genuine busy/processing states; **all toasts auto-dismiss in 5 s**, including errors | Proposal sections 8, 10 | One permitted busy indicator, static under reduced motion; error toasts persist; success toasts pause on hover/focus (DESIGN 9.1, 14) |
| 7 | **Inconsistent breakpoints**: drawer below 900 px, desktop at 1024 px, tablet 640-1023 px (900-1023 undefined); minimum width 360 px (WCAG reflow needs 320 px) | Proposal sections 6-7 | Three breakpoints, drawer below 1024 px, minimum 320 px (DESIGN 8) |
| 8 | **Top bar with search + CTA** suggests a global search that no API supports and splits actions across two places | Proposal section 6 | Top bar is navigation only; actions in the page header; filter only where a list exists |
| 9 | **Only three screens specified** (Phase 1). Study Partner, Quizzes, Progress, Recommendations, Study plan, results and every dialog were deferred, although they are the MVP | Proposal sections 12 | Nine screen specifications (11.1-11.9, incl. quiz list/detail/attempt/results), a 13-item dialog catalogue and system states, each with states, data and gates (DESIGN 11) |
| 10 | **No treatment of the product's core promises**: citations, "not found in your materials", failure/retry, processing stages, estimate evidence, model provenance | absent | Dedicated components and states (DESIGN 9.2, 11.4, 11.8) |
| 11 | **Privacy notice demoted to a popover trigger**, but `07` section 9 requires a notice at first run and in settings | `07` section 9 | Always-visible line at the point of use + dialog reachable from Preferences |
| 12 | **Per-card Delete** invites accidental destruction of a whole subject | Proposal section 12 | Delete lives in Edit subject, with typed-name confirmation |
| 13 | Mastery shown by 3 hues + dot only; unassessed has no distinct, colour-independent mark | Proposal section 2 | Four-level **mastery glyph** (ring fill) plus label |
| 14 | **Generic composition**: card grid of subjects, beige + violet with no product-specific structure; "signature" was a dot | Proposal section 2 | Subject index, citation markers, evidence lines, real processing stages (DESIGN 2.4); anti-slop gate (19.3) |
| 15 | Missing: forced-colours, focus management, live regions, form-error behaviour, keyboard map, copy deck, error-code mapping, polling rules, loading-delay rule, per-component responsive behaviour, verification matrix | absent | Added (DESIGN 8, 10, 13, 19) |
| 16 | Dark theme "warm graphite" (#171614 family) is brown-black; muddy beside violet and skews chart colours | Proposal section 3 | Neutral graphite (#161618 family); warm only in the paper theme |

### 1.3 Missing
Information architecture and route table; sidebar collapsed-rail behaviour; page-by-page screens beyond Phase 1; component behaviour for forms, dialogs, popovers, drawer, toasts; state matrix; user journeys; dependency/phase matrix; deferred-scope list; acceptance criteria with a verification matrix; the list of open dependencies.

### 1.4 Removed or reconsidered
Per-card delete; top-bar search/CTA; duplicated subject sub-navigation in the sidebar; chart threshold lines; bare `overall_percent`; `streak_days`; JS-only system theme; 5-second error toasts; the Phase-1 upload panel; the persistent "info" banner replaced by a point-of-use notice.

## 2. Answers to the challenged decisions
| Question | Verdict |
|---|---|
| Persistent collapsible sidebar + contextual top bar | **Confirmed, with a changed division of labour.** Sidebar = subject switcher (justified by short, bounded list; frequent switching). Top bar = breadcrumb + subject sections (visible together, single source). Rail shows monograms |
| Global vs subject navigation clearly distinguished | Yes: different controls, different places, a rule listing what each may contain (DESIGN 4.2) |
| Structure of the nine experiences | Subject overview owns topics; Progress owns mastery **and** recommendations (the spec's journey F-4 is one flow); Plan separate; Quiz split into list/detail/attempt/results |
| Dashboard statistics backed by real data at the right phase | Table in DESIGN 15.1-15.3; no global dashboard exists because no cross-subject API does |
| Empty/loading/error/processing/success/populated | Matrix (10.1), polling (10.2), error-code copy (10.3), per screen (11) |
| Upload and processing | Real four-stage stepper from `processing_stage`; failures mapped from `error_code`; no invented progress percentage |
| Grounded answers, citations, insufficient sources | GroundingLabel, CitationMarker, SourceList, NotCoveredNotice, "Not answered" (9.2, 11.4) |
| Quiz-taking and results | One question at a time, no hints, review step, answers mirrored to `sessionStorage`, deterministic results with text-marked correctness; source lines blocked on an API gap (U-3) |
| Distinctive, calm, academic visual system | Retained paper/graphite/violet per the brief, **with an explicit risk note** (U-15) and distinctiveness coming from structure |
| Light and dark genuinely specified | Full token sets, verified contrast, CSS-first mechanism, persistence, forced-colours |
| Responsive behaviour | Three breakpoints; per-element table; 320 px reflow |
| Accessibility and keyboard precision | WCAG 2.2 AA baseline; keyboard map; live regions; focus rules; testing requirements |
| Feasible with vanilla HTML/CSS/JS | Yes: native `<dialog>`, `popover`, `<details>`, `inert`; CSP implications (CSSOM styles only) spelled out; one file-layout amendment needed (U-1) |

## 3. Mapping of the final design to the actual MVP functionality
| Specification requirement | Screen(s) | Spec source |
|---|---|---|
| Courses, topics, prerequisites, progress (LMS-1..5) | My subjects, Overview, topic/subject dialogs | `CRS-*`, `TOP-*` |
| PDF upload, validation, processing status, failure, reprocess, delete (MAT-1..6) | Materials, upload dialog | `MAT-*` |
| Grounded Q&A, summarise, explain, history, sources, not-covered (SP-1..6) | Study Partner | `SP-*` |
| Quiz generation, attempts, deterministic scoring, feedback, no early answer key (QZ-1..6) | Quizzes, attempt, results | `QZ-*` |
| Learning analytics, mastery, weak topics, visualisation (AN-1..4) | Progress, Overview | `AN-*`, `CRS-6` |
| Model provenance and honesty (ML-3..6) | Progress disclosure, results estimator label | `ML-2`, `QZ-8` |
| Recommendations with reasons (REC-1..2) | Progress "Next to study" | `REC-*` |
| Study plan, tasks, adjust (PLN-1..4) | Study plan | `PLN-*` |
| Security: CSP, no inner HTML, safe rendering, privacy notice (`07`) | Sections 17-18, composer line, "Your data" dialog | `07` |
| Out of MVP: collaboration, auth screens, meetings, React | Absent (section 16) | `11` D-12 |

## 4. Unresolved decisions and dependencies (identical to DESIGN section 20)
**Need a decision or an API/spec amendment before implementation**
- **U-1** Amend `02` section 6 frontend file list (shell, icons, marks, empty state, polling helper, `theme-init.js`).
- **U-3** Quiz results cannot show question sources: `QZ-7/8` return only `source_chunk_ids`. Needs an API addition (`sources[]` with material title and pages) or acceptance that quizzes carry no source line.
- **U-4** `PlanOut`/`TaskOut`, plan `warnings`, and quiz `error_code` are not enumerated in `04`.
- **U-5** `01` section 7 promises a page-jump link, `MAT-7` serves attachments and CSP forbids embeds: pick "page text only" (assumed) or design an inline viewer under a security review.
- **U-6** Upload limits are not exposed by the API; UI cannot state them (expose through `SYS-1` if wanted).
- **U-10** Repeated attempts of the same questions and mastery honesty (ML owner).
- **U-11** Archive semantics and list ordering.
- **U-16** LLM provider (D-01) affects copy.

**Assumptions that are safe defaults but should be confirmed**
- **U-2** Materials section is linked only once processing exists (roadmap lists the list in T-109 and upload in T-208).
- **U-7, U-8, U-9** thresholds not drawn, `streak_days` not shown, "100+" material counts.
- **U-12** "P0/P1" in `AGENTS.md` = MUST/SHOULD of `01`/`09`.
- **U-14** failed questions stay in history.

**For the reviewer**
- **U-13** The anti-slop benchmark was applied from public summaries of the Unslop philosophy only; the working gate is DESIGN 19.3.
- **U-15** Paper + violet is a commonly generated combination; judge the real screenshots and revisit the accent only if the result feels generic.

## 5. Limits of this work
- Spec inconsistencies found outside the design remit (for example `AGENTS.md` cites `docs/09` section 5 for tasks and mentions `CODE_QUALITY.md` and `PROJECT_ENGINEERING_LOG.md`, which are not in the supplied ZIP) were not changed.
- Browser support assumptions (native `<dialog>`, `popover`, `inert`) are stated in DESIGN 17.6 and need confirmation on the demo machine.
- The design has not been implemented, rendered or user-tested.
