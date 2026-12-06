# IntelliLearn - Frontend Design Specification

| | |
|---|---|
| **Document** | `docs/DESIGN.md` |
| **Version / status** | v2.0 - **Draft for independent challenge. Not approved.** Supersedes the proposed v1.0 (6 Dec 2026) |
| **Authoritative for** | Product-facing frontend design: information architecture, navigation, application shell, screens, components, states, design tokens, light/dark themes, responsive behaviour, accessibility, motion, display-data dependencies, visual acceptance criteria |
| **Not authoritative for** | Product scope and tiers (`01`), architecture and frontend file layout (`02`), API and error codes (`04`), security controls (`07`), tests (`08`), phases and tasks (`09`). Where this document disagrees with those, **they win**, and the disagreement is recorded in section 20 |
| **Stack constraint** | HTML5, CSS3, ES modules, vanilla JavaScript. No React, Next.js, Bootstrap, Tailwind, icon/font/CSS/JS CDNs, or build step (`02` section 5, T-19; `07` section 11) |

Document references: `01` = `docs/01_PRD_AND_USER_FLOWS.md`, `02` = `02_ARCHITECTURE.md`, `03` = `03_DATABASE.md`, `04` = `04_API_SPECIFICATION.md`, `05` = `05_AI_LLM_RAG_AGENTS.md`, `06` = `06_ML_ENGINE.md`, `07` = `07_SECURITY.md`, `08` = `08_TESTING_AND_DEBUGGING.md`, `09` = `09_ROADMAP_AND_TASKS.md`, `11` = `11_DECISIONS_AND_RISKS.md`. Endpoint ids (e.g. `MAT-2`) are those of `04` section 5. Task ids (e.g. `T-208`) are those of `09` section 4.

---

## 1. How to read and apply this document

1. **Normative language.** MUST / MUST NOT / SHOULD / MAY carry their usual meanings. Tiers MUST / SHOULD / COULD on features are the tiers of `01` section 2.3 (the root `AGENTS.md` calls the first two "P0" and "P1"; see section 20, item U-12).
2. **Phase gating rule (single rule, applies everywhere).** A navigation item, control or displayed figure exists in the UI **only when the endpoint that supplies it is implemented and has passed its acceptance tests** (the task listed in section 15). Before that it is **absent** - not disabled, not greyed, not labelled "coming soon". A control that is *temporarily unavailable because of data* (for example, "New quiz" when no material is ready) is shown **disabled with a visible reason**.
3. **No invented data.** Every number, label and status on screen comes from an API response listed in section 15, or is a pure client-side derivation of one (for example "14 days left" from `target_date`). Sample values in this document (for example "Unit 3 notes") illustrate layout only and MUST NOT appear in code as fixtures, defaults or placeholders.
4. **Where this document is silent**, the implementer MUST NOT invent a pattern; reuse an existing component (section 9) or raise it through the change process of `AGENTS.md`.

## 2. Product positioning, user and design goals

### 2.1 Product and user
IntelliLearn is a **personal study workspace**. One learner (the MVP is single-user; `11` D-12) creates *subjects*, organises *topics*, uploads PDF *materials*, asks a Study Partner questions that are answered from those materials, practises with quizzes that the backend scores, and sees *estimated* mastery with explained recommendations and a study plan.

It is not a course marketplace, an instructor portal, a video-course site, a generic chatbot dashboard, or a collaboration tool. There is no concept of "other users" anywhere in the UI.

**Target user:** a university student studying for examinations from their own notes and textbooks, working alone, in sessions of 20-90 minutes, mostly on a laptop and sometimes on a phone. They are comfortable with software, are time-pressed, and are sceptical of AI answers they cannot check. They want to know *what to study next* and *whether an answer can be trusted*.

### 2.2 Design goals (ordered; earlier goals win conflicts)
1. **Trust through evidence.** Every AI statement shows where it came from, or says plainly that it has no source. Every estimate shows how much evidence stands behind it.
2. **Reading and thinking come first.** Long-form content (answers, explanations, questions) is set for sustained reading: comfortable measure, stable layout, no distracting motion.
3. **Always know where you are and what is next.** A learner can name the subject and section they are in, and the single most useful next action is visible.
4. **Honest, quiet interface.** No fake metrics, no gamification, no hype, no decoration that carries no meaning.
5. **Works everywhere in the stack.** Fully usable by keyboard, at 320 px width, at 200% text size, in light, dark and forced-colours modes, using only the approved technologies.

### 2.3 Design principles (each is testable in review)
| # | Principle | Review test |
|---|---|---|
| P-1 | **Grounded or labelled.** AI text is either cited or marked "Not based on your materials" | Any screenshot of an answer shows one of the two |
| P-2 | **Estimates look like estimates.** Mastery is shown with evidence count and an "early estimate" flag when confidence is low; never as a grade | No bare percentage of mastery without "based on N answers" nearby |
| P-3 | **State is explicit.** Every async object shows its real state (`uploaded`, `processing` + stage, `ready`, `failed` + reason) | No spinner without a named state |
| P-4 | **One primary action per view**, one accent-filled control per viewport | Count accent-filled buttons in a screenshot: <= 1 |
| P-5 | **Structure over decoration.** Hierarchy comes from type, spacing and hairlines, not boxes, shadows or colour fills | Remove all colour except the accent: hierarchy still reads |
| P-6 | **Colour never carries meaning alone.** Every status has a label or shape | Greyscale screenshot remains understandable |
| P-7 | **Destructive actions name their consequences** and are never one click | Each delete dialog states what is removed |
| P-8 | **Absent beats disabled beats lying.** Unbuilt features are absent; data-dependent controls explain themselves | Phase gating rule (section 1) |
| P-9 | **Reuse before inventing.** New UI uses an existing component or extends one | Component inventory (section 9) is the only source of widgets |

### 2.4 Distinctiveness: where this product's character comes from
A palette alone does not make an interface distinctive; paper-toned neutrals and a violet accent are themselves common defaults of generated interfaces. Distinctiveness here comes from **product-specific decisions**, which MUST be preserved:
1. **Citation markers and source lines** (section 9.2): answers are annotated like a study text, with numbered source keys that resolve to material title and page range.
2. **The mastery glyph** (section 9.1): a small ring that fills in thirds for *not assessed / needs attention / developing / strong*, readable without colour.
3. **Subject index** instead of a card grid: the list of subjects is a dense, scannable index, like a notebook's contents page (section 11.1).
4. **Evidence lines** ("Based on 12 answers", "Early estimate") attached to every estimate.
5. **Processing as a real sequence**: material processing is shown as the actual pipeline stages from the API (section 9.2), not a generic spinner.
6. **A single, quiet accent** used only for interaction (links, primary action, focus, selection) and for the main chart series.

**Anti-slop benchmark.** The Unslop philosophy and similar anti-slop guidance share one test: *if this interface could be moved onto another product and nothing would feel wrong, no decisions were made.* Section 19.3 turns that into a review gate. (The benchmark was applied from publicly available summaries of that philosophy; see section 20, U-13.)

## 3. Vocabulary and mapping to the system

The UI uses learner-facing words; code, routes, API and database keep the specification's names.

| UI label | System term | Notes |
|---|---|---|
| Subject | `course` (`courses`, `course_id`, route segment `courses`) | The word "course" MUST NOT appear in UI copy (it suggests a marketplace). Route paths keep `courses` (`01` section 7) |
| Topic | `topic` | |
| Material | `material` | PDF only |
| Passage | `document_chunk` | Shown only as a count ("61 passages") |
| Study Partner | study_partner module, `conversations`/`messages` | |
| Quiz | `quiz`, `attempt` | |
| Progress | analytics module (`analytics` route segment) | The page also hosts recommendations |
| Next to study | `recommendations` | |
| Study plan | `study_plans`, `study_tasks` | |
| Mastery (estimated) | `topic_mastery.mastery_score` | Defined in `06` section 2 as an estimated probability of answering a typical question correctly |

Status vocabularies (labels) are defined once, in section 9.1 and section 10.4.

## 4. Information architecture and navigation

### 4.1 Sitemap and routes (hash router, `01` section 7)
```
#/courses                                   My subjects (default; "#/" redirects here)
#/courses/:id                               Subject overview (+ topics)
#/courses/:id/materials                     Materials
#/courses/:id/study-partner                 Study Partner (new conversation)
#/courses/:id/study-partner/:conversationId Study Partner (open conversation)
#/courses/:id/quizzes                       Quizzes (list)
#/courses/:id/quizzes/:quizId               Quiz detail (attempts)
#/courses/:id/quizzes/:quizId/attempts/:attemptId   Attempt (in progress) or results (submitted)
#/courses/:id/analytics                     Progress (mastery, next to study, history)
#/courses/:id/plan                          Study plan
```
- Query-like parameters inside the hash (for prefilled forms, e.g. `#/courses/:id/quizzes?new=1&topic=:topicId`) are allowed because the router is application-owned. Keys are limited to `new`, `topic`, `mode`.
- Unknown route or a subject the API returns 404 for (not found *or* not owned, `04` section 4) shows the **Not found** state (section 11.11) - never a blank page.
- Section routes appear in the UI only when their phase gate (section 1) is satisfied (section 15.3).

### 4.2 Two levels of navigation, clearly separated
| Level | Control | Contains | Where | Never contains |
|---|---|---|---|---|
| **Global (workspace)** | Sidebar | "My subjects" and the learner's own subjects (switcher); preferences | Left, persistent >= 1024 px; drawer below | Subject sections, topics, materials, conversations |
| **Subject** | Section navigation in the top bar | Overview, Materials, Study Partner, Quizzes, Progress, Study plan | Row beneath the breadcrumb, only inside a subject | Other subjects, global items |
| **Page** | Page header actions and in-page controls | The page's primary and secondary actions | Inside the main column | Navigation to other sections |

**Why this split (audit rationale).** The product has **one** global destination - the list of subjects - because every capability is subject-scoped and the API has no cross-subject endpoints (section 15.4). A sidebar holding a single link would be dead space and the original design duplicated subject navigation in two places. Here the sidebar earns its persistence as a **subject switcher** (a learner moves between subjects often, and the list is short and bounded), and subject sections live in exactly one place - the top bar - where they are always visible next to the breadcrumb that names the current subject.

### 4.3 Navigation rules
- Breadcrumb: `My subjects / <Subject name> / <Section>`; each ancestor is a link; the last item is plain text with `aria-current="page"`. Subject name is truncated with ellipsis at the container width (full name in `title`).
- The sidebar lists at most **12** subjects (alphabetical, active status only), then a link "All subjects (n)". It never lists topics, materials, conversations or quizzes.
- The current subject is marked in the sidebar (`aria-current="page"` when on a subject route) and in the breadcrumb.
- Subject section navigation is a `<nav aria-label="Subject sections">` of **links** (not ARIA tabs, because each destination is a page); the current section has `aria-current="page"`.
- There is **no global search, notification centre, profile page, account menu, help centre or cross-subject dashboard** in the MVP (no API supports them; section 16).
- Back behaviour: browser back works for every route; modals and drawers do not create history entries; closing them returns focus to the invoking control.

## 5. Application shell

### 5.1 Structure
```
<body>
  <a class="skip-link" href="#app-root">Skip to main content</a>
  <div class="shell">
    <aside class="sidebar" aria-label="Workspace">...</aside>
    <div class="shell__main">
      <header class="topbar">           <!-- breadcrumb + subject sections -->
      <main id="app-root" tabindex="-1">  <!-- page content -->
    </div>
  </div>
  <div id="live-polite"  class="visually-hidden" aria-live="polite"></div>
  <div id="live-assertive" class="visually-hidden" role="alert"></div>
  <div id="toast-region" popover="manual"></div>
</body>
```
Landmarks: one `aside`, one `header`, one `main`, plus `nav`s with distinct `aria-label`s ("Workspace", "Breadcrumb", "Subject sections"). Page `h1` lives inside `main`.

### 5.2 Sidebar
| Property | Specification |
|---|---|
| Widths | Expanded **248 px**; collapsed rail **64 px**. Collapsing is **instant** (no width animation) |
| Visibility | Persistent at >= 1024 px. Below 1024 px it is a **drawer** (section 8) |
| Persistence | `localStorage` key `intellilearn.sidebar` = `expanded` \| `collapsed` (desktop only). Drawer state is never persisted |
| Header | Product mark (simple geometric SVG, no gradient) + wordmark "IntelliLearn" + collapse button (`aria-expanded`, `aria-controls`, label "Collapse sidebar"/"Expand sidebar") |
| Primary item | "My subjects" link (`#/courses`) with the subject count |
| Subject list | Group label "Subjects" (not a link); one link per subject (title, truncated). Source: `CRS-2` (`status=active`, `limit=100`, sorted client-side by title) |
| Collapsed content | "My subjects" icon, then one **monogram tile** per subject (the subject `code` if present else the first two letters of the title; `aria-label` = full title; `title` attribute = full title). Tiles are neutral - **no per-subject colours** |
| Footer | "Preferences" button (opens the popover, section 5.5) showing the seeded user's `display_name` (`SYS-2`) in expanded mode; icon-only in collapsed mode |
| Active state | Selected row: `--accent-soft` background, `--text-primary`, weight 500, plus `aria-current`. Hover: `--bg-subtle` |
| Empty | No subjects: the list is replaced by the text "No subjects yet" (muted) |

### 5.3 Top bar (contextual navigation)
- Height **56 px** (breadcrumb row). Inside a subject a **section navigation row of 44 px** sits directly beneath (total 100 px). Both are one sticky region (`position: sticky; top: 0`) on the canvas background with a 1 px hairline beneath. No blur, no shadow.
- Left: drawer button (< 1024 px only) and breadcrumb. Right: **empty** in the MVP. (No search and no actions: page actions live in the page header, so there is exactly one place to look for them.)
- On My subjects the bar shows just the breadcrumb "My subjects".
- Section navigation items: Overview, Materials, Study Partner, Quizzes, Progress, Study plan - each shown only when its gate is satisfied (section 15.3). Active item: `--text-primary`, weight 500, 2 px `--accent` underline; inactive: `--text-secondary`. Overflowing items scroll horizontally within the row (section 8); the active item is scrolled into view on route change.

### 5.4 Page header and main region
- Every page begins with a **page header**: `h1` (left), optional one-line supporting text, and an actions group (right; wraps below the title on narrow widths). Exactly **one** primary (accent-filled) action at most.
- Main column: padding `24 px` (>= 1024), `16 px` (< 640). Maximum content width **1120 px** for lists and dashboards, **720 px** (`--measure`) for reading content (Study Partner thread, quiz questions, explanations) centred within the column. Pages never exceed the viewport width (no horizontal page scroll) at any width >= 320 px.
- Route change: update `document.title` to `<Page> - <Subject> - IntelliLearn`; move focus to the page `h1` (`tabindex="-1"`); announce the new page title through `#live-polite`.

### 5.5 Preferences popover (not a page)
Native `popover` anchored to the sidebar footer button. Contents: (1) **Theme** radio group: System, Light, Dark (section 7); (2) **Your data** button opening the privacy dialog (section 11.10) whose text is the notice mandated by `07` section 9; (3) **Status** line: app version and system status from `SYS-1` (`ok` or `degraded` with the affected parts named). It contains nothing else - no account, sign-out, language or notification settings.

### 5.6 Global status banner
Shown above the page header **only** when `SYS-1` reports `status = "degraded"` or a request returned `503`. Names the failing part in plain words (database, search index, embedding model, AI provider not configured) and offers "Check again". It is a persistent inline alert (section 10.1), not a toast.

## 6. Design tokens

All values are CSS custom properties on `:root` in `css/tokens.css`. Components MUST reference tokens, never literals (except 1 px hairline widths and `0`).

### 6.1 Colour
Foundations: **light = "Paper"** (warm off-white), **dark = "Graphite"** (neutral near-black). Accent: one restrained violet (light: deep for contrast; dark: lavender). Semantic colours are muted and always paired with text.

| Token | Light "Paper" | Dark "Graphite" | Role |
|---|---|---|---|
| `--bg-canvas` | `#F7F5F1` | `#161618` | Page background (main region, top bar) |
| `--bg-sidebar` | `#EFECE5` | `#111113` | Sidebar |
| `--bg-surface` | `#FFFFFF` | `#1D1D20` | Dialogs, popovers, inputs, toasts, the single-panel container where a panel is justified |
| `--bg-subtle` | `#ECE8E0` | `#27272B` | Hover and pressed rows, inset areas (code, skeleton blocks) |
| `--border-hairline` | `rgba(28,25,23,0.12)` | `rgba(236,236,239,0.10)` | Dividers, row separators, container outlines (decorative) |
| `--border-control` | `#8A847C` | `#767680` | Outlines of inputs, checkboxes, radios (identifies the control; >= 3:1) |
| `--text-primary` | `#1C1917` | `#ECECEF` | Headings, body |
| `--text-secondary` | `#57534E` | `#ABABB3` | Supporting copy |
| `--text-muted` | `#68625B` | `#8F8F98` | Meta, timestamps, counts, hints |
| `--accent` | `#5B46B5` | `#B7A6F7` | Links, primary button fill, focus ring, selection, main chart series |
| `--accent-hover` | `#4B3799` | `#CBBEFA` | Hover/pressed of accent |
| `--accent-ink` | `#FFFFFF` | `#161618` | Text/icon on accent fill |
| `--accent-soft` | `rgba(91,70,181,0.12)` | `rgba(183,166,247,0.16)` | Selected navigation and selection tint |
| `--focus-ring` | `var(--accent)` | `var(--accent)` | 2 px outline, 2 px offset |
| `--success` | `#15693B` | `#6FCB92` | `ready`, `strong`, correct answers |
| `--warn` | `#8A4B08` | `#E2B04E` | `developing`, cautions |
| `--danger` | `#B3261E` | `#F29088` | `failed`, `needs attention`, destructive |
| `--danger-ink` | `#FFFFFF` | `#161618` | Text on destructive filled button |
| `--success-soft` `--warn-soft` `--danger-soft` | `rgba(21,105,59,0.12)` `rgba(138,75,8,0.12)` `rgba(179,38,30,0.12)` | `rgba(111,203,146,0.16)` `rgba(226,176,78,0.16)` `rgba(242,144,136,0.16)` | Chip and inline-alert backgrounds |
| `--scrim` | `rgba(28,25,23,0.45)` | `rgba(0,0,0,0.60)` | Behind dialogs and the drawer |
| `--shadow-overlay` | `0 8px 24px rgba(28,25,23,0.12)` | `0 8px 24px rgba(0,0,0,0.50)` | Dialogs, popovers, toasts **only** |

Notes: *processing* is shown with `--accent` (it is activity, not a warning); *uploaded* with `--text-muted`. There is no gradient, glow, coloured shadow or tinted card anywhere. Charts use only: `--accent` (primary series), `--text-muted` (comparison series, drawn dashed), `--border-hairline` (grid), and the status colours for status marks.

**Hue rationale.** Paper (warm) and Graphite (neutral) are deliberately different temperatures: paper reads as paper only when warm, while a warm brown-black dark theme turns muddy beside violet and distorts chart colours.

### 6.2 Verified contrast
Ratios are WCAG 2.1 relative-luminance ratios computed from the hex values above (translucent tokens composited over the stated background). Required: 4.5:1 text, 3:1 non-text. **All pairs below pass in both themes.** The implementation MUST keep this table true (any token change requires recomputation).

| Pair | Light | Dark | Required | Result |
|---|---|---|---|---|
| text-primary on canvas | 16.06:1 | 15.33:1 | 4.5:1 | pass |
| text-primary on sidebar | 14.82:1 | 16.00:1 | 4.5:1 | pass |
| text-primary on surface | 17.49:1 | 14.26:1 | 4.5:1 | pass |
| text-primary on subtle (hover/selected rows) | 14.31:1 | 12.62:1 | 4.5:1 | pass |
| text-primary on accent-soft (active nav, sidebar) | 12.46:1 | 12.04:1 | 4.5:1 | pass |
| text-secondary on canvas | 7.01:1 | 7.92:1 | 4.5:1 | pass |
| text-secondary on surface | 7.63:1 | 7.37:1 | 4.5:1 | pass |
| text-secondary on subtle | 6.24:1 | 6.52:1 | 4.5:1 | pass |
| text-muted on canvas | 5.53:1 | 5.64:1 | 4.5:1 | pass |
| text-muted on sidebar | 5.10:1 | 5.88:1 | 4.5:1 | pass |
| text-muted on surface | 6.02:1 | 5.25:1 | 4.5:1 | pass |
| text-muted on subtle | 4.93:1 | 4.64:1 | 4.5:1 | pass |
| accent text/link on canvas | 6.45:1 | 8.44:1 | 4.5:1 | pass |
| accent text/link on surface | 7.03:1 | 7.86:1 | 4.5:1 | pass |
| accent text/link on subtle | 5.75:1 | 6.95:1 | 4.5:1 | pass |
| accent text on accent-soft (sidebar) | 5.01:1 | 6.63:1 | 4.5:1 | pass |
| accent-ink on accent (primary button) | 7.03:1 | 8.44:1 | 4.5:1 | pass |
| accent-ink on accent-hover | 9.11:1 | 10.57:1 | 4.5:1 | pass |
| success text on surface | 6.74:1 | 8.51:1 | 4.5:1 | pass |
| success text on subtle | 5.52:1 | 7.53:1 | 4.5:1 | pass |
| success text on success-soft chip (on canvas) | 5.19:1 | 6.71:1 | 4.5:1 | pass |
| warn text on surface | 6.79:1 | 8.45:1 | 4.5:1 | pass |
| warn text on subtle | 5.56:1 | 7.48:1 | 4.5:1 | pass |
| warn text on warn-soft chip (on canvas) | 5.25:1 | 6.63:1 | 4.5:1 | pass |
| danger text on surface | 6.54:1 | 7.30:1 | 4.5:1 | pass |
| danger text on subtle | 5.35:1 | 6.46:1 | 4.5:1 | pass |
| danger text on danger-soft chip (on canvas) | 4.95:1 | 5.93:1 | 4.5:1 | pass |
| danger-ink on danger (destructive button) | 6.54:1 | 7.85:1 | 4.5:1 | pass |
| border-control on canvas (input/checkbox outline) | 3.40:1 | 4.02:1 | 3.0:1 | pass |
| border-control on surface | 3.70:1 | 3.74:1 | 3.0:1 | pass |
| border-control on subtle | 3.03:1 | 3.31:1 | 3.0:1 | pass |
| focus ring (accent) on canvas | 6.45:1 | 8.44:1 | 3.0:1 | pass |
| focus ring (accent) on surface | 7.03:1 | 7.86:1 | 3.0:1 | pass |
| focus ring (accent) on sidebar | 5.96:1 | 8.81:1 | 3.0:1 | pass |
| status dot success on surface | 6.74:1 | 8.51:1 | 3.0:1 | pass |
| status dot warn on surface | 6.79:1 | 8.45:1 | 3.0:1 | pass |
| status dot danger on surface | 6.54:1 | 7.30:1 | 3.0:1 | pass |
| status dot accent on surface | 7.03:1 | 7.86:1 | 3.0:1 | pass |

The earlier proposal's table was accurate for the pairs it listed, but its `--text-muted`/`--warn` on hover backgrounds, its `--success` on the sidebar, and its `--border-strong` (about 1.5:1 on white) failed or was unmeasured; those pairings are covered above.

### 6.3 Typography
Fonts are the platform stack only; **no web-font files** in the MVP (`07` section 11). Consequence: appearance differs slightly across operating systems; layout must tolerate that.

| Token | Value |
|---|---|
| `--font-sans` | `"Segoe UI Variable Text", "Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif` |
| `--font-mono` | `ui-monospace, "Cascadia Mono", Consolas, "SFMono-Regular", Menlo, monospace` |

Rules: root font size is the browser default (16 px) and all sizes are in `rem` so browser text-size settings work; sentence case everywhere; **no italics** and no uppercase/tracked labels; weights **400, 500, 600** only (600 for `h1` only); `font-variant-numeric: tabular-nums` on every count, percentage, date and score; `text-wrap: balance` on headings, `text-wrap: pretty` on reading text; `hyphens: manual`.

| Role | Size | Line height | Weight | Use |
|---|---|---|---|---|
| `h1` page title | 1.5rem (< 1024) / 1.75rem (>= 1024) | 1.25 | 600 | One per page |
| `h2` section | 1.125rem | 1.35 | 500 | Page sections |
| `h3` item group | 1rem | 1.4 | 500 | Group headings (day in plan, topic path) |
| Reading | 1rem | 1.65 | 400 | Answers, summaries, quiz questions, explanations (max line length `--measure` = 68ch) |
| UI | 0.875rem | 1.5 | 400 / 500 | Controls, nav, list rows |
| Meta | 0.75rem | 1.4 | 400 | Timestamps, counts, hints. Never below 0.75rem |
| Mono | 0.8125rem | 1.5 | 400 | File sizes, identifiers (`request_id`) |

### 6.4 Spacing, sizing, borders, radii, elevation
- **Space scale** (`--space-1..`): 4, 8, 12, 16, 20, 24, 32, 40, 48, 64 px. Inside a control group 4-8; between related items 12-16; between sections 32; page padding per section 5.4.
- **Control heights:** 36 px (pointer: fine, >= 640 px), **44 px** (coarse pointer or < 640 px). Compact buttons 32 px only in dense lists on fine pointers. Every interactive target is at least 24x24 CSS px (WCAG 2.2) and 44x44 on touch layouts.
- **Borders:** 1 px `--border-hairline` for separators and container outlines; 1 px `--border-control` for form controls (2 px accent when focused or selected). Lists use **row dividers**, not boxes around every row.
- **Radii:** `--radius-sm` 4 px (chips, keycaps, citation markers), `--radius-md` 8 px (controls, rows, popovers), `--radius-lg` 12 px (dialogs, the occasional panel). Inner radius = outer radius - padding; never round a rectangle that touches the viewport edge.
- **Elevation:** none for content. Only dialogs, popovers and toasts have `--shadow-overlay`, plus a 1 px hairline. Dark theme relies on the hairline and surface step, not shadow.
- **Containers:** a bordered/filled panel is allowed only where content is a *self-contained object* (a dialog, an alert, a source snippet, a quiz question being answered). **Panels MUST NOT be nested**, and page sections are separated by whitespace and `h2`s, not boxes.

### 6.5 Icons
Hand-authored inline SVG, built with `document.createElementNS` (no `innerHTML`, no icon font or library, no emoji, no emoji-like glyph characters as icons). Grid 20x20, stroke 1.5, `stroke-linecap/linejoin: round`, `fill: none`, colour `currentColor`; rendered at 16 or 20 px. An icon that carries meaning has a text label or `aria-label`; decorative icons are `aria-hidden="true"`. Icon-only buttons have `aria-label` and a native `title`.
Inventory (and nothing else without a design change): `subjects`, `menu`, `panel-left` (collapse/expand), `plus`, `search`, `upload`, `file-pdf`, `download`, `edit`, `trash`, `check`, `x`, `chevron-right`, `chevron-down`, `chevron-left`, `info`, `alert`, `sun`, `moon`, `monitor`, `send`, `message` (Study Partner), `list-check` (Quizzes), `bars` (Progress), `calendar` (Plan), `refresh`, `copy`, `external-link`, `preferences`.

## 7. Themes: behaviour and persistence

- **Modes:** `system` (default), `light`, `dark`. The control is a three-option radio group (section 5.5).
- **Mechanism (CSS-first, no flash).**
  1. `:root` defines the light tokens and `color-scheme: light`.
  2. `@media (prefers-color-scheme: dark) { :root:not([data-theme]) { ...dark tokens...; color-scheme: dark; } }` implements **system** mode with no JavaScript.
  3. `:root[data-theme="light"]` and `:root[data-theme="dark"]` hold the explicit tokens (the dark block is written once and shared via a single selector list).
  4. `<meta name="color-scheme" content="light dark">` is present.
- **Persistence.** `localStorage` key `intellilearn.theme` = `light` | `dark` | `system` (absent = `system`). Access is wrapped in `try/catch`; if storage is unavailable the choice lasts for the session only, and the UI still works.
- **Pre-paint application.** A small **external** script `js/theme-init.js` (`<script src>` in `<head>`, no `defer`, no inline code - CSP `script-src 'self'`) reads the key and, for explicit `light`/`dark`, sets `data-theme` on `<html>` before first paint. For `system` it sets nothing.
- **Live changes.** Choosing a mode updates `data-theme` immediately (removing it for `system`), saves the key, and re-renders nothing else - all colours come from tokens, including SVG charts (`stroke`/`fill` set to `currentColor` or `var(--token)` via classes, never hard-coded hex).
- **Forced colours (Windows High Contrast).** `@media (forced-colors: active)`: borders use `CanvasText`; focus outline `Highlight` (never `outline: none`); filled buttons keep a visible 1 px border; the mastery glyph, status marks and chart marks use `CanvasText`/`Highlight` and rely on shape and text, not hue.
- **Images/SVG:** the product mark and icons use `currentColor`, so they need no theme variants.
- **Testing:** both themes, every screen, every state (section 19.2).

## 8. Responsive behaviour

Literal breakpoints (CSS custom properties cannot be used in media queries). Mobile-first CSS; `min-width` queries.

| Name | Width | Shell | Content |
|---|---|---|---|
| **Compact** | 320-639 px | Sidebar = drawer; top bar 56 px with drawer button and shortened breadcrumb; section nav scrolls horizontally | Single column; 44 px controls; page padding 16 px |
| **Medium** | 640-1023 px | Sidebar = drawer; full breadcrumb | Single column up to `--measure`/1120; two-column forms allowed |
| **Wide** | >= 1024 px | Persistent sidebar (248/64 px) | Full layouts: subject index columns, Study Partner with conversation list, plan with side summary |

Minimum supported width **320 px** (WCAG reflow); primary mobile test width **390 px**; desktop test width **1440 px**; tablet test width **768 px**.

| Element | Compact | Medium | Wide |
|---|---|---|---|
| Breadcrumb | Shows `<` plus current subject (or "My subjects"); the full trail is available through the drawer/back link | Full trail, truncated | Full trail |
| Subject index row | Stacked: name, then counts line | Name + counts on one line | Columns: name/description, topics, materials, target date |
| Page header actions | Below title, full-width primary button | Right of title | Right of title |
| Study Partner | Thread only; "Conversations" button opens a dialog list | Same as Compact | Conversation list (260 px) beside the thread |
| Quiz attempt | Question + stacked options; question map in a dialog | Same | Question left, question map in a narrow column |
| Progress | Topic rows stacked; charts full width, 200 px high | Same | Mastery list and chart side by side where both exist |
| Plan | Day groups stacked | Same | Day groups; summary stays in header |
| Dialogs | Full-height sheet (bottom-aligned, `max-height: 100dvh`) | Centred, max 560 px | Centred, max 560 px (720 px for the plan form) |
| Tables | None used. Data rows are lists; if a data grid is ever needed it scrolls inside its own container | | |

Rules: no horizontal page scroll at any width (only the section-nav row and pre-formatted code scroll horizontally inside their own containers); use `dvh` for full-height regions; text must remain readable at 200% browser zoom and 400% zoom at 320 px width without loss of content or function; hover-only behaviour is never required (every hover affordance has a focus/tap equivalent); no layout depends on a specific device.


---

## 9. Component inventory and behaviour

Components are built from semantic HTML first; custom ARIA only where native elements cannot do the job. Each is implemented once and reused (P-9). Class naming is BEM-like; **no inline `style` attributes and no inline event-handler attributes** (CSP, section 18). Dynamic values (widths, positions) are applied with classes, SVG attributes, or the CSSOM (`element.style.setProperty`), which CSP permits.

### 9.1 Foundational components

| Component | Specification |
|---|---|
| **Button** | Native `<button>`. Variants: **primary** (`--accent` fill, `--accent-ink` text; at most one per view/viewport), **secondary** (`--bg-surface` fill, 1 px `--border-control`), **quiet** (no border; for row-level actions), **destructive** (`--danger` fill, `--danger-ink`; only inside confirmation dialogs and "danger zone" blocks). Height per section 6.4; 8 px radius; 500 weight; icon (16 px) optional before label. States: hover (`--accent-hover` / `--bg-subtle`), pressed (same as hover, no movement), focus (ring), disabled (`disabled` attribute; 55% opacity is **not** relied on for meaning - the reason text is adjacent), **busy** (`aria-busy="true"`, label unchanged, leading busy indicator, click ignored). Links that navigate are `<a>`, never buttons |
| **IconButton** | Quiet button, 36/44 px square, `aria-label` + `title`; never the only control for a destructive action |
| **Link** | `--accent`, underlined on hover and always underlined within running text; external links get `external-link` icon, `target="_blank"`, `rel="noopener noreferrer"` |
| **Field** | `<label>` above control (never placeholder-as-label), optional hint (`aria-describedby`), error text (`aria-describedby`, `aria-invalid="true"`) with `alert` icon and text; required fields marked with the word "required" in the label text for screen readers and a visible "(required)" suffix is **not** used - optional fields say "(optional)" instead |
| **TextField / TextArea** | `--bg-surface`, 1 px `--border-control`, 8 px radius, focus = 2 px accent outline. TextArea auto-grows to a max of 8 lines, then scrolls. Character counter appears only within 10% of `maxlength` |
| **Select** | Native `<select>` (styled borders/colours only); long lists (topics) use it too |
| **DateField** | Native `<input type="date">`; value format `YYYY-MM-DD` as the API requires |
| **NumberField** | `<input type="number">` with min/max/step from the API limits |
| **Checkbox / Radio / Segmented** | Native inputs with custom visuals via `appearance`/`::before`; 20 px mark inside a 44 px (touch) / 32 px label target. Segmented control = radio group visually joined; arrow keys move selection (native) |
| **FileField** | Native `<input type="file" accept=".pdf,application/pdf">` styled as a secondary button plus the chosen file name. No custom drag-and-drop in the MVP |
| **Dialog** | Native `<dialog>` opened with `showModal()`: built-in focus trap, `Esc`, inert background. Header `h2`, body, footer with actions (primary right, cancel left of it). Focus starts on the first field (forms) or the least destructive button (confirmations). Closing returns focus to the invoker. Backdrop click closes only non-destructive, non-dirty dialogs. A dialog with unsaved edits asks nothing extra (Cancel discards) except the plan form (kept short). Motion per section 14 |
| **Drawer** | The sidebar content in a native `<dialog>` that slides from the left (max 320 px / 88% width); closes on `Esc`, scrim click, route change, or selecting an item. Opener has `aria-expanded` |
| **Popover** | Native `popover` attribute (light dismiss, `Esc`), anchored by CSS; used for Preferences and the Study Partner scope picker |
| **Toast** | In `#toast-region` (top layer, so above dialogs), bottom-right on wide, bottom-full-width on compact, max 3 stacked. **Success/info:** `role="status"`, auto-dismiss after 6 s, pauses on hover/focus, has a dismiss button. **Error:** `role="alert"`, **does not auto-dismiss**, shows the message, a short reference ("Ref c1f0a9d2" from `request_id`, with a copy button) and an optional action. A toast is never the only place an error appears for a form (the form shows it inline too) |
| **InlineAlert** | A bordered block (`--border-hairline` + semantic icon + `--*-soft` background) with title (500), text, optional actions. Variants: info, success, warning, error. Errors from loading a region use this with a **Try again** button |
| **StatusIndicator** | `<span>`: 8 px dot + text label. Never colour alone. Mapping in the table below |
| **MasteryGlyph** | 12 px SVG ring; the ring fills 0, 1/3, 2/3, full for *not assessed, needs attention, developing, strong*; colour `--border-control`, `--danger`, `--warn`, `--success`; always followed by its text label. Also used in charts' legends |
| **Chip** | 4 px radius, 12 px text, `--bg-subtle` (neutral) or `--*-soft` background with the same-hue text; carries information only (topic name, difficulty, reason code, task type) - never decorative; not interactive unless it is an `<a>`/`<button>` |
| **EmptyState** | Heading (h2/h3), one or two plain sentences saying what this area is for and the next step, and **one** primary action. No illustration, no icon larger than 20 px. Variants: *first-use* (nothing exists yet), *no-results* (filter yields nothing; action "Clear filter"), *blocked* (a prerequisite is missing; action links to the prerequisite) |
| **Skeleton** | Static (non-animated) `--bg-subtle` blocks matching the real layout's dimensions to prevent layout shift; `aria-hidden="true"` with a visually hidden "Loading <thing>" inside the region (`aria-busy="true"` on the region) |
| **BusyIndicator** | 16 px arc rotating at 0.9 s linear **only while a named operation is in flight** (a request, a processing stage). With `prefers-reduced-motion` it is replaced by a static ring and the adjacent text. At most one visible per region |
| **Disclosure** | Native `<details>/<summary>` for expandable snippets, extra info, "Show data" tables. Summary has a chevron icon rotated by CSS state |
| **SectionNav / Breadcrumb** | Section 4.3 and 5.3 |
| **List** | `<ul>` of rows separated by 1 px hairlines; row hover `--bg-subtle`; a row that navigates has **one** anchor (the title) whose hit area stretches over the row (`::after` absolutely positioned) while secondary controls sit above it |
| **LoadMore** | Button "Load more" (secondary, full row) for paginated lists (`limit`/`offset`, `total` shown as "Showing 20 of 63") - no infinite scroll |

**Status vocabulary (single source).**
| Object | Value | Label | Mark colour |
|---|---|---|---|
| Material | `uploaded` | Uploaded | `--text-muted` |
| | `processing` | Processing | `--accent` (+ stage, section 9.2) |
| | `ready` | Ready | `--success` |
| | `failed` | Failed | `--danger` |
| | `deleting` | Removing | `--text-muted` |
| Quiz | `generating` / `ready` / `failed` | Generating questions / Ready / Could not generate | accent / success / danger |
| Attempt | `in_progress` / `submitted` | In progress / Submitted | accent / `--text-muted` |
| Topic mastery | `unassessed` / `weak` / `developing` / `strong` | Not assessed / Needs attention / Developing / Strong | per MasteryGlyph |
| Recommendation | `active` / `dismissed` / `completed` / `superseded` | (active shown without a mark) / Dismissed / Done / - | muted |
| Task | `pending` / `in_progress` / `completed` / `skipped` | To do / In progress / Done / Skipped | muted / accent / success / muted |

### 9.2 Domain components

| Component | Specification |
|---|---|
| **SubjectRow** | One row of the subject index (section 11.1): title (the single anchor), optional `code` chip, one-line description (clamped, muted), counts "6 topics, 4 materials", target date if set. The row has no delete control (deletion lives in Edit subject) |
| **TopicRow** | Row in the topic tree: disclosure button (if it has children), title, "General" chip if `is_default`, material count (client-derived from `MAT-2`), `MasteryGlyph` + label when analytics exist (gate: section 15.3), "Requires: A, B" line (names resolved client-side from `prerequisite_topic_ids`) when present, and two quiet icon buttons: **Add subtopic**, **Edit**. Nested lists use `<ul>` with `margin-inline-start` indentation and a 1 px hairline guide; depth is not limited by the UI beyond 6 visible levels (deeper levels indent no further) |
| **MaterialRow** | File icon, title, original filename (muted, mono not required), topic chip, `StatusIndicator`; when `ready`: "24 pages, 61 passages, 1.0 MB"; when `processing`: the **ProcessingStepper**; when `failed`: an InlineAlert (mapped message + **Reprocess** and **Delete**). Actions (quiet): Download, Edit, Delete (and **Preview text** - COULD - opening a dialog listing passages from `MAT-8`) |
| **ProcessingStepper** | Ordered list of the four real stages - Extracting text, Splitting into passages, Preparing for search, Indexing - with the current `processing_stage` marked (check = done, BusyIndicator = current, muted = pending). Before the first stage reports (`status = uploaded`) it shows "Waiting to start". It is **only** driven by `status` and `processing_stage`; no percentage is shown because none exists. `aria-live="polite"` announces stage changes (throttled to one announcement per change) |
| **MessageTurn** | Study Partner thread entry (section 11.4). User turn: label "You", time, mode chip if not Ask, plain text with preserved line breaks. Assistant turn: label "Study Partner", time, **GroundingLabel**, answer body (reading type), **SourceList** |
| **GroundingLabel** | Above the answer. Grounded: "Based on your materials" + count. Not grounded: "Not based on your materials" (`--warn` text with `info` icon). Always text, never colour alone |
| **CitationMarker** | In the answer, `[S1]` markers whose label exists in the response's `sources` become small `<button>` keys (4 px radius, 12 px text, `--accent-soft` fill, accent text, text content = `S1`). Activating a marker moves focus to the matching source in the SourceList and opens its snippet. Markers whose label does **not** exist in `sources` stay plain text (never a broken link) |
| **SourceList** | `<ol>` under the answer. Each item: key (`S1`), material title, "pp. 4-5" (or "p. 4"), similarity not shown, and a Disclosure that reveals the snippet (`snippet`, plain text). Sources with `cited = false` go in a collapsed group "Also searched, not used". If `material_id` is null (material deleted) the title still shows (snapshot) with the note "Material no longer available" |
| **NotCoveredNotice** | Assistant turn where `grounded = false`, `sources = []` and mode is Ask: heading "Not found in your materials", the server's sentence, and actions **Change scope** and **Answer from general knowledge** (re-sends the same text with `allow_general_knowledge: true`; the resulting turn is labelled "Not based on your materials") |
| **QuizQuestion** | Question number ("Question 3 of 5"), `h2` question text (reading type), a `<fieldset>` + `<legend>` (the question) of four radio options. Option row min 48 px, full width, 1 px `--border-control`; selected = 2 px accent border + filled radio. No correct/incorrect hint before submission. "Clear selection" quiet button |
| **QuestionMap** | Row/grid of numbered buttons (1..N) each with state text for screen readers ("Question 2, answered" / "not answered" / "current"); visually: answered = filled `--accent-soft`, current = 2 px accent outline, unanswered = hairline outline (and a dot is not relied on) |
| **ResultReview** | Per question: number, text, the four options each with a leading mark **and** a text tag - "Your answer" and/or "Correct answer" (icons `check`/`x` accompany, never colour alone) - then the explanation (reading type) and the topic chip |
| **MasteryRow** | Topic title, MasteryGlyph + label, estimate as a percentage in tabular numerals, a thin SVG bar (0-100, `--accent` fill on `--bg-subtle` track; no bar for *not assessed*), and the **EvidenceLine** |
| **EvidenceLine** | Muted text: "Based on 12 answers" and, when `confidence < 0.4`, "Early estimate". If `estimator = "ml_model"`: "Model estimate" with a Disclosure "How is this calculated?" (section 11.8) |
| **RecommendationItem** | Rank number, topic title (link to the relevant action), type sentence, reason **Chips**, the server's `explanation` (reading type), and actions: the primary action for its `rec_type` (section 11.8), **Dismiss**, **Mark done** |
| **PlanDay** | `h3` date heading ("Tue 8 Dec", plus "Today") followed by TaskRows and the day's total minutes |
| **TaskRow** | Checkbox "Mark done" (PATCH status), title, topic chip, type label, "25 min", quiet **Edit**; completed rows get a strikethrough-free treatment: muted text + "Done" mark (no line-through, which harms legibility) |
| **Chart primitives** | `charts.js` produces SVG with `role="img"`, `<title>` and `<desc>`, plus a **Disclosure "Show data"** containing a real list/table of the plotted values. Gridlines `--border-hairline`; series `--accent` (solid) and `--text-muted` (dashed); axis text 12 px `--text-muted`; no animation; no gradient fills; no threshold lines (the thresholds are not exposed by the API, section 20 U-7) |

## 10. States and feedback system

### 10.1 State matrix (applies to every region that loads or changes data)
| State | Presentation | Rules |
|---|---|---|
| **Initial loading** | Skeleton matching the layout (page header text is real if known) | Shown only if the request takes longer than **150 ms**; earlier responses render directly. Never a full-screen spinner |
| **Refreshing** | Existing content stays; a BusyIndicator + "Updating..." appears in the region header | No content jump |
| **Empty - first use** | EmptyState (first-use variant) | One primary action |
| **Empty - filtered** | EmptyState (no-results) | "Clear filter" |
| **Blocked** | EmptyState (blocked variant) | Action = the missing prerequisite |
| **Error - region** | InlineAlert error in place of the region, mapped message (section 10.3), **Try again** (reads), `request_id` ref | Content already shown is kept when a *refresh* fails, with an inline warning |
| **Error - action** | Inline error in the dialog/form + (for non-form actions) error toast | Form data is preserved |
| **Processing** | StatusIndicator + ProcessingStepper (materials), "Generating questions" (quizzes), pending turn (Study Partner) | Polling rules in 10.2 |
| **Success** | Success toast for completed background-ish actions (created, saved, deleted); no toast when the result is immediately visible (e.g. a new row appears) | Toasts are brief: "Subject deleted" |
| **Populated** | Real data, tabular numerals, dates formatted with `Intl.DateTimeFormat(undefined, ...)` | |
| **Offline / unreachable** | InlineAlert "Can't reach IntelliLearn" with **Try again**; the global banner appears if `SYS-1` fails | Distinguish from API errors (no `error` body) |

### 10.2 Polling and timing rules
- **Materials:** while any listed material has `status` in {`uploaded`, `processing`, `deleting`}, refresh `MAT-2` (the current list filter) every **2 s**, backing off to **5 s** after 30 s (`01` section 6.2). Stop when none remain, when the page is left, or while the tab is hidden (`visibilitychange`); resume on return with an immediate refresh.
- **Quizzes:** while a quiz is `generating`, poll `QZ-3` for that quiz (list: `QZ-2`) every 2 s, backing off to 5 s after 30 s. After 90 s show "This is taking longer than usual" (still polling); the server decides failure.
- **Study Partner:** the message request is a single synchronous call; there is no streaming. While pending show the user turn and an assistant placeholder "Working on an answer" with a BusyIndicator. No progress claims ("searching...", "reading...") are shown because the API reports no stages.
- Polling errors: three consecutive failures stop polling and show an InlineAlert with **Try again**.

### 10.3 Error presentation and copy
Messages are mapped from `error.code` (`04` section 2); the server `message` is a fallback only and is never trusted as HTML. A failed region shows: the mapped message, what the learner can do, and "Ref" + first 8 characters of `request_id` with a copy button. 422 `details.fields` are mapped to the matching form fields (first invalid field receives focus; a summary line "N fields need attention" precedes the form when more than one).

| Code (HTTP) | Message shown | Action |
|---|---|---|
| `duplicate_course` (409) | You already have a subject with this name. | Edit name |
| `duplicate_topic` (409) | A topic with this name already exists in this place. | Edit name |
| `topic_cycle` (409) | A topic cannot be moved inside itself. | Choose another parent |
| `prerequisite_cycle` (409) | These prerequisites would loop back to this topic. | Adjust prerequisites |
| `cross_course_prerequisite` (422) | Prerequisites must be topics from this subject. | - |
| `topic_not_empty` (409) | This topic still contains materials or subtopics. | Offer cascade confirmation (11.10) |
| `default_topic_protected` (409) | The General topic cannot be deleted. | - |
| `duplicate_material` (409) | This file is already in the subject. | Link to the existing material (`details.material_id`) |
| `file_too_large` (413) | This file is larger than the upload limit. | Choose another file |
| `invalid_file_type` (415) | Only PDF files can be uploaded. | Choose another file |
| `pdf_encrypted` (422) | This PDF is password-protected. Remove the password and upload it again. | - |
| `pdf_corrupt` (422) | This PDF could not be read. | Choose another file |
| `pdf_too_many_pages` (422) | This PDF has too many pages. Split it and upload the parts. | - |
| `no_extractable_text` (material failed) | No readable text was found. Scanned pages are not supported yet. | Delete / upload a text PDF |
| `extraction_timeout` (material failed) | Reading this PDF took too long. | Reprocess / split the PDF |
| `embedding_unavailable` (material failed) | The search model is not available right now. | Reprocess |
| `index_write_failed` / `internal_error` (material failed) | Something went wrong while preparing this file. | Reprocess |
| `material_busy` (409) | This material is being processed. Try again when it is ready. | - |
| `no_ready_material` (409) | Add a PDF and wait until it is ready first. | Go to Materials |
| `index_unavailable` (503) | Search is unavailable right now. The index may be rebuilding. | Try again |
| `llm_not_configured` (503) | The AI provider is not set up. | (Show setup hint, section 11.4) |
| `llm_unavailable` (502) | The AI provider did not respond. Your question was saved. | Try again |
| `llm_invalid_output` (502/quiz) | The AI returned an answer that could not be used. | Try again |
| `insufficient_valid_questions` (quiz failed) | Not enough valid questions could be generated from this material. | Try another topic or smaller quiz |
| `rate_limited` (429) | Too many requests. Wait a moment before trying again. | Show `Retry-After` seconds when present |
| `quiz_not_ready` (409) | This quiz is not ready yet. | - |
| `attempt_in_progress` (409) | You already have an attempt in progress. | **Resume** (`details.attempt_id`) |
| `attempt_already_submitted` (409) | This attempt was already submitted. | View results |
| `invalid_answers` (422) | Some answers could not be accepted. Reload and try again. | Reload attempt |
| `active_plan_exists` (409) | This subject already has an active plan. | Open it (`details.plan_id`) |
| `invalid_window` / `no_study_days` (422) | Choose an end date after the start date, with at least one study day. | Fix form |
| `nothing_to_plan` (409) | There is nothing to plan yet. Add materials first. | Go to Materials |
| `plan_not_active` (409) | This plan is no longer active. | - |
| `recommendation_not_active` (409) | This recommendation is no longer current. | Refresh |
| `database_unavailable` (503) | IntelliLearn cannot reach its database. | Try again |
| 401 / 403 | You do not have access to this. (Not expected in single-user mode.) | - |
| 404 | Not found, or it is not yours. | Go to My subjects |
| 413 / 415 / other 4xx without a code | The request could not be completed. | - |
| 5xx without a code | Something went wrong on our side. | Try again |
| Network failure | Can't reach IntelliLearn. Check that the app is running. | Try again |

### 10.4 Copy rules
Plain, specific, sentence case; no exclamation marks, no emoji, no "AI-powered/smart/magic" language; say what happened and what to do; the product speaks about "your materials", never "the knowledge base". Dates use `Intl.DateTimeFormat`; relative times ("2 hours ago") use `Intl.RelativeTimeFormat` with the absolute time in `title`/`<time datetime>`. Numbers use `Intl.NumberFormat`. Mastery percentages are integers.

Reason-code labels (`06` section 10): `LOW_MASTERY` "Low estimated mastery"; `NOT_ASSESSED` "Not assessed yet"; `LOW_CONFIDENCE` "Few answers so far"; `STALE` "Not practised recently"; `PREREQ_WEAK` "A prerequisite needs work"; `DEADLINE_NEAR` "Target date is close"; `RECENT_DECLINE` "Recent answers were weaker". An unknown code renders as the neutral chip "Other reason" (the UI never prints raw codes).
Task-type labels: `read` Read, `review` Review, `quiz` Quiz. Difficulty: Easy, Medium, Hard, Mixed.


---

## 11. Screen specifications (MVP)

Every screen lists: purpose, layout and hierarchy, components, primary/secondary actions, states, navigation, data. "Gate" names the roadmap task(s) after which the element exists (section 15.3). Illustrative copy is in quotes.

### 11.1 My subjects - `#/courses`
**Purpose.** Enter the workspace; see all subjects; create one.
**Layout.** Page header: `h1` "My subjects"; actions: **Add subject** (primary). Below: the **subject index** (one SubjectRow per subject, hairline-separated, no cards). When more than 8 subjects exist, a Filter field ("Filter subjects", client-side on title/code) appears above the index. A text button "Show archived (n)" appears only if archived subjects exist.
**Row content (wide).** Columns: title + code chip + one-line description | "6 topics" | "4 materials" | "Target 20 Dec". Compact: stacked as in section 8.
**Actions.** Primary: Add subject (dialog 11.10-a). Row click -> `#/courses/:id`. Secondary: filter, show archived.
**States.**
- *Loading:* three skeleton rows.
- *Empty (first use):* EmptyState "Create your first subject" - "A subject is a space for one thing you are studying. Add topics, upload your PDFs, then ask questions and practise." + **Add subject**. Below it a plain three-line ordered list "1. Add topics 2. Upload PDFs 3. Ask questions and take quizzes" (text only).
- *Filtered empty:* no-results EmptyState.
- *Error:* region InlineAlert with Try again; the sidebar shows its own error line if its list failed.
- *Populated:* index as described; archived hidden by default.
**Navigation.** Row -> subject overview; the sidebar subject list mirrors this data.
**Data.** `CRS-2` (`CourseOut`: `id,title,code,description,target_date,status,counts{topics,materials,ready_materials}`) - gate T-106/T-109. `CRS-1` on create. No cross-subject statistics exist or are shown.

### 11.2 Subject overview - `#/courses/:id`
**Purpose.** The subject's home: orient the learner, show structure (topics), and point to the one most useful next step.
**Layout (top to bottom).**
1. Page header: `h1` subject title (+ code chip); supporting line: description (clamped to 2 lines, "Show more" Disclosure) ; target date line "Target date 20 Dec 2026, 14 days left" (client-derived; omitted if no date; past dates read "Target date passed"); actions: **Add topic** (primary), **Edit subject** (secondary).
2. **Next step** line (one at most; section below).
3. **At a glance**: a compact definition list (not cards): Topics (n), Materials (n, "m ready"). Once analytics exist (gate T-406): "On track" (`topics_mastered`) and "Not assessed" (`topics_unassessed`) from `CRS-6`, plus "Questions answered" (`AN-1`).
4. **Topics**: `h2` + the topic tree (TopicRows).
**Next step rule (exactly one, first match).**
| Condition (from loaded data) | Text and action |
|---|---|
| `counts.materials = 0` | "Upload a PDF to start studying." -> Materials |
| materials exist, `counts.ready_materials = 0` | "Your materials are still processing." -> Materials |
| ready materials, no quiz exists (needs `QZ-2`) | "Ask a question or take a quiz on your materials." -> Study Partner / Quizzes |
| `AN-1.weak_topics` not empty (gate T-406) | "n topics need attention." -> Progress |
| otherwise | (none) |
**Topic tree behaviour.** Sorted by `position`, then title. Branches collapsed by default except the path to a topic being edited; expanded state is kept per subject in memory (not persisted). The `General` topic is a normal row with a "General" chip. **Add topic** and **Add subtopic** open the topic dialog (11.10-b); **Edit** opens it for editing, including parent, prerequisites and (for non-default topics) **Delete topic**. There is no drag-and-drop and no reorder control in the MVP (section 16).
**States.** Loading: skeleton header + 4 rows. Empty tree: only `General` exists - the tree shows it with a muted hint "Add topics to organise your materials." Error: region alert; a 404 shows Not found (11.11).
**Navigation.** Section nav (Overview active); topic rows do not navigate (topics are managed here); a material count in a row links to `#/courses/:id/materials` filtered by that topic (`?topic=`).
**Data.** `CRS-3` (course + counts); `TOP-2?tree=true`; `MAT-2` (client-derived per-topic material counts; `limit=100`, if `total > 100` the counts are labelled "100+" - U-9); from gate T-406: `CRS-6`, `AN-1`, `AN-2` (topic status per row). Edit/Delete subject: `CRS-4`, `CRS-5`.

### 11.3 Materials - `#/courses/:id/materials`
**Purpose.** Add, monitor and manage the PDFs that everything else is built from.
**Layout.** Page header `h1` "Materials", actions: **Upload PDF** (primary). A filter row: topic Select ("All topics" + topics) and, when any non-ready material exists, a status Select. Then the list of MaterialRows (flat, newest first), each with its topic chip. `LoadMore` if `total > limit`.
**Upload dialog (11.10-c).** Fields: PDF file (required), Topic (Select, default = the `is_default` topic), Title (optional; placeholder = file name without extension). Hint: "PDF files with selectable text. Scanned pages are not supported yet." The size limit is **not** stated numerically (the API does not expose it, U-6); the server's `file_too_large` is mapped (10.3). Submit -> `MAT-1` (202). On success the dialog closes, the new row appears with `uploaded`/`processing`, polling starts, and focus moves to the new row's title. On error the dialog stays open with the inline mapped error (duplicate -> link to the existing material).
**Row states.** *uploaded*: "Waiting to start". *processing*: ProcessingStepper. *ready*: "24 pages, 61 passages, 1.0 MB", Download, Edit, Delete. *failed*: InlineAlert (mapped by `error_code`, 10.3) + **Reprocess** (`MAT-6`) and **Delete**. *deleting*: row muted with "Removing", no actions.
**Actions.** Primary: Upload PDF. Row: Download (`MAT-7`, a plain link; browser downloads), Edit (dialog: title, topic; disabled while processing with reason "Available when processing finishes", `material_busy`), Delete (confirmation naming consequences), Reprocess (failed only), Preview text (COULD, `MAT-8`).
**Source-page note.** Downloads are attachments (`04` MAT-7), so the UI does **not** promise "open at page N"; page numbers are shown as text only (U-5).
**States.** Loading: 3 skeleton rows. Empty: EmptyState "No materials yet" - "Upload a PDF of your notes or a textbook chapter. IntelliLearn reads its text so the Study Partner can answer from it." + **Upload PDF**. Filtered empty. Error alert. Polling per 10.2.
**Navigation.** Row title does not navigate (there is no material detail page in the MVP); the topic chip links to the Overview.
**Data.** `MAT-1..8` (`MaterialOut`). Gate: list/upload/status need T-107 (storage) and T-204 (processing); the Materials section is exposed when T-204 is complete (U-2).

### 11.4 Study Partner - `#/courses/:id/study-partner[/:conversationId]`
**Purpose.** Ask questions, get summaries and plain-language explanations that are answered **from the subject's materials**, with checkable sources.
**Layout (wide).** Page header `h1` "Study Partner"; actions: **New conversation** (secondary). Two columns: conversation list (260 px: title, relative time; rename and delete as quiet icon buttons) and the thread column (measure 720 px). Compact/medium: the thread only, with a **Conversations** button (secondary) opening the list in a dialog.
**Thread.** MessageTurns, oldest first, in a scroll region (`role="log"`, `aria-live` **off**; new assistant turns are announced through `#live-polite` as "Answer received, based on N sources" / "Answer received, not based on your materials"). The thread scrolls to the new turn **only if** the learner was at the bottom. History loads the **latest** page first (`limit=50`, offset from `total`) with **Load earlier messages** at the top.
**Composer (sticky, bottom of the column).** In order: a **scope line** (button "Searching: All materials" / "Searching: <Topic>" / "Searching: 3 materials" -> opens the scope popover); the **mode** Segmented control (Ask | Summarise | Explain); a TextArea ("Ask about your materials", `maxlength` 4000, labelled); **Send** (primary, `send` icon + "Send"); hint "Ctrl+Enter to send" (Cmd+Enter on macOS). Enter inserts a new line (avoids accidental sends and works with IME and touch keyboards). A single persistent line beneath: "Your question and short excerpts from your materials are sent to the configured AI provider." (`07` section 9) with a link "Your data" (dialog 11.10-f).
**Scope popover.** Radio group: *All materials* / *One topic* (Select) / *Specific materials* (checkbox list of ready materials, max 10). Applies to the next messages in this conversation; shown on each user turn as a muted "Scope: ..." line.
**Modes.** *Ask* (`qa`). *Summarise* requires a topic scope or exactly one material - otherwise the mode is disabled with the reason "Choose a topic or one material to summarise." *Explain* behaves like Ask with simpler language. Summarise/Explain are SHOULD (gate T-207).
**Turn presentation.** Per section 9.2 (MessageTurn, GroundingLabel, CitationMarker, SourceList, NotCoveredNotice). Answer text is rendered through the whitelist `renderMarkdownLite` only (`07` section 7.3).
**States.**
- *No ready materials:* the thread area shows a *blocked* EmptyState "Add a PDF first" + **Go to Materials**; the composer is hidden (not disabled).
- *First conversation, empty thread:* a short prompt list is **not** shown (no canned suggestions). A single muted line: "Ask a question, or choose Summarise to condense a topic."
- *Pending:* user turn appears immediately; assistant placeholder "Working on an answer" + BusyIndicator; the composer is disabled and Send shows busy. There is no cancel (the request is synchronous and the server stores the question regardless).
- *Success grounded / not grounded / not covered:* as 9.2.
- *Failure:* the user turn gets the label "Not answered" with an InlineAlert (mapped message) and **Try again** (re-sends the same text as a new message; the earlier failed turn remains in history). `rate_limited`: Send is disabled for `Retry-After` seconds with a text countdown. `llm_not_configured` (from `SYS-1.llm_configured = false` or a 503): the composer is replaced by an InlineAlert "The AI provider is not set up. Add the provider settings to `.env` and restart the app." with a link to nothing else.
- *Loading conversation:* skeleton turns.
**Navigation.** Selecting a conversation sets the route to its id. **New conversation** clears the thread client-side; the conversation is **created on the first send** (`SP-1` then `SP-6`) so no empty conversations exist. Deleting the open conversation returns to the empty thread.
**Data.** `SP-1..6` (`04` section 5.5), `MAT-2` (scope lists), `TOP-2` (topic scope), `SYS-1` (`llm_configured`). Gate: T-206 + T-208 (Ask), T-207 (Summarise/Explain).

### 11.5 Quizzes - `#/courses/:id/quizzes` and quiz detail
**Purpose.** Generate practice quizzes from the materials, take them, and review attempts.
**List layout.** Header `h1` "Quizzes", actions: **New quiz** (primary). List rows: title (link), topic chip (or "Whole subject"), difficulty chip, "5 questions", created date, StatusIndicator. Filter: topic Select. LoadMore.
**New quiz dialog (11.10-d).** Fields: Topic (Select: "Whole subject" + topics), Number of questions (NumberField 1-20, default 5), Difficulty (Segmented: Mixed default, Easy, Medium, Hard), Title (optional). A persistent line: "Questions are written by the AI provider from excerpts of your materials." Disabled with reason when `ready_materials = 0` ("Add a PDF and wait until it is ready."). Submit -> `QZ-1` (202); the dialog closes; the new row shows "Generating questions" (polling 10.2); focus moves to the row.
**Quiz detail (`#/courses/:id/quizzes/:quizId`).** Header: title, meta (topic, difficulty, count, date), actions: **Start attempt** (primary; **Resume attempt** if an open attempt exists, from `attempt_in_progress` details) and **Delete quiz** (quiet destructive -> confirmation). Below: "Attempts" list (`QZ-6`): date, score "4 of 5", duration; each links to its results. Empty attempts: "You have not attempted this quiz yet."
**States.** *generating* (row/detail: text only + BusyIndicator, no questions shown); *failed* (mapped message + **Try again** which opens the New quiz dialog prefilled, and **Delete**); *ready*.
**Navigation.** Start/resume -> attempt route; row -> detail.
**Data.** `QZ-1..8`, `TOP-2`, `CRS-3` (`ready_materials`). Gate: T-302 + T-304.

### 11.6 Quiz attempt - `#/courses/:id/quizzes/:quizId/attempts/:attemptId` (in progress)
**Purpose.** Answer one question at a time without hints, then submit for deterministic scoring.
**Layout.** Header: quiz title, "Question 3 of 5", **Leave quiz** (quiet link). Reading column (720 px): QuizQuestion; footer bar: **Previous**, **Next** (secondary), **Skip**-equivalent is simply Next. On the last question, Next becomes **Review answers**. Wide: QuestionMap in a narrow column right of the question; compact/medium: a "Questions" button opens the map in a dialog.
**Review step (same route, no new URL).** `h2` "Review your answers"; the QuestionMap plus a sentence: "2 questions are not answered. Unanswered questions are marked incorrect." Actions: **Submit quiz** (primary), **Back to questions**.
**Behaviour.** Answers are held in memory and mirrored to `sessionStorage` key `intellilearn.attempt.<attemptId>` (try/catch; cleared after submit) so a reload does not lose them. Time per question is accumulated silently while the question is visible and the tab is focused and sent as `time_taken_seconds` (no timer is displayed; this value is used as a feature, `06` section 4). The correct answers and explanations are **never** present in the page before submission (`QZ-3` does not return them).
**Leave quiz.** Navigates to quiz detail; the attempt remains `in_progress` ("Resume attempt"). No confirmation (nothing is lost).
**Submit.** `QZ-8`; on success navigate (replace) to the results view. Errors: `attempt_already_submitted` -> results; network/5xx -> InlineAlert in the review step with **Try again**, answers preserved; `invalid_answers` -> reload attempt message.
**States.** Loading question skeleton; error alert; if the quiz or attempt is not found -> Not found.
**Keyboard.** Section 13.3.
**Data.** `QZ-3` (questions), `QZ-5` (start), `QZ-7` (resume check), `QZ-8`. Gate: T-302 + T-304.

### 11.7 Quiz results - same route when the attempt is `submitted`
**Purpose.** Show what happened, why, and what changed in the estimate.
**Layout.** `h1` "Results" with the quiz title beneath.
1. **Summary:** "4 of 5 correct" (large, tabular), percentage, duration - as text, not a dial.
2. **By topic:** list "Deadlocks: 1 of 2" from `topic_breakdown`.
3. **Estimate update:** per topic from `mastery_update`: "Deadlocks 50% to 58%" with the EvidenceLine (confidence) and the estimator label ("Baseline estimate" or "Model estimate"); a Disclosure "How is this calculated?" (11.8). Shown with the caution line "Estimates change as you answer more questions."
4. **Review:** filter Segmented "All | Incorrect only"; ResultReview per question.
**Actions.** Primary: **Back to quiz** (to detail). Secondary: **Start new attempt** (`QZ-5`); **See progress** (gate T-406) -> Progress.
**Source references.** The results response carries `source_chunk_ids` only, which cannot be resolved to a material and page without a further endpoint; **source lines are omitted** from ResultReview until the API provides them (U-3). Topic chips are shown.
**States.** Loading skeleton; error alert. Results are readable any time later from the attempts list (`QZ-7`).
**Data.** `QZ-8`/`QZ-7` response (`score,max_score,percentage,duration_seconds,results[],topic_breakdown[],mastery_update[]`), `TOP-2` for titles if absent. Gate: T-302 + T-304 (mastery fields from T-303).

### 11.8 Progress - `#/courses/:id/analytics`
**Purpose.** Understand where the learner stands, what to study next, and how that estimate is produced.
**Layout (top to bottom).**
1. Header `h1` "Progress"; actions: **Refresh recommendations** (primary).
2. **Summary line** (definition list): Questions answered (`questions_answered`), Overall accuracy (`overall_accuracy`, "answers marked correct"), Last activity (`last_activity_at`). `streak_days` is **not displayed** (undefined in the spec, U-8).
3. **Next to study** (`h2`): RecommendationItems from `REC-1` (rank order, max 8). Primary action by `rec_type`: `assess_topic`/`practice_quiz` -> "Practise this topic" (opens New quiz dialog prefilled with the topic); `review_topic`/`study_material` -> "Open materials" (Materials filtered by the topic/material); Dismiss (`REC-3` `dismissed`) and Mark done (`completed`).
4. **Topic mastery** (`h2`): MasteryRows from `AN-2` (sorted: needs attention, developing, not assessed, strong; then title). A footnote Disclosure **How are these calculated?**: states that mastery is an *estimate* of the chance of answering a typical question on the topic correctly; that it is computed by the baseline estimator (recency-weighted accuracy) or, if an active model exists (`ML-2`), by that model with its `dataset_source` and the plain-language note "trained on external data; not validated on your answers" when `dataset_source = public_dataset` or "pipeline-validation data only" for synthetic; and that nothing here claims to measure or improve learning.
5. **Accuracy over time** (`h2`; COULD): SVG line chart from `AN-3` (accuracy per attempt, solid; baseline mastery after each attempt, dashed), topic Select filter, "Show data" Disclosure. Hidden until at least 3 points exist.
6. **Activity** (`h2`; COULD): daily activity bars from `AN-4` (last 30 days) with "Show data". Hidden until data exists.
**States.**
- *No attempts yet* (`attempts_total = 0`): one *blocked* EmptyState "Take a quiz to see your progress" + **Go to Quizzes**; sections 3-6 are not rendered (no zeros, no empty charts).
- *Attempts but no recommendations:* section 3 shows EmptyState "No recommendations yet" + **Generate recommendations** (the page never POSTs on load).
- *Refreshing:* button busy; list keeps old items until new ones arrive; focus stays on the button; announcement "Recommendations updated, n items".
- *All topics strong / none to recommend:* "Nothing needs attention right now."
- *Error:* per-section InlineAlert so one failing endpoint does not blank the page.
**Navigation.** Recommendation and mastery actions as above; section nav.
**Data.** `AN-1`, `AN-2`, `AN-3`, `AN-4`, `REC-1..3`, `ML-2` (provenance), `CRS-6` (Overview only). Thresholds are **not** drawn as lines (not in the API, U-7); the server-provided `status` classifies topics. Gate: T-303 (API), T-404 (REC), T-402/T-403 (model provenance), T-406 (UI).

### 11.9 Study plan - `#/courses/:id/plan`
**Purpose.** Turn priorities into dated, time-boxed tasks and keep the plan current.
**Layout.** Header `h1` "Study plan"; actions: with no active plan **Create plan** (primary); with an active plan **Adjust plan** (secondary), **Add task** (secondary), **Archive plan** (quiet). A summary line: window "8 Dec to 20 Dec", "60 minutes a day", and the native `<progress>` + text "7 of 18 tasks done" (`PLN-3 progress`). Then PlanDays in date order; an **Overdue** group first when pending tasks have a due date before the client's local today.
**Create plan dialog (11.10-e).** Start date (default today), End date (default the subject's `target_date` if set and in the future, else start + 7 days), Daily minutes (NumberField 15-480, step 15, default 60), Study days (seven checkboxes, default Mon-Fri), and the hint "Tasks are chosen from the topics that need the most attention." The request sends `today` = the browser's local date. (The AI-wording option `use_llm_wording` is not offered in the MVP - COULD.)
**Adjust.** Confirmation dialog: "Pending tasks from today will be rescheduled using your latest results. Tasks you have completed, skipped or started stay as they are." -> `PLN-6`.
**Task actions.** Checkbox (done / not done - PATCH `status`), Edit dialog (title, description, due date within the window, minutes, **Skip**, **Delete task**), Add task dialog (topic, title, type, due date, minutes).
**States.** *No ready material / `nothing_to_plan`:* blocked EmptyState -> Materials. *No active plan:* EmptyState "No study plan yet" - "Choose your dates and daily time; IntelliLearn schedules tasks for the topics that need work first." + **Create plan**. *Warning after create/adjust* (`insufficient_time`, if present in the response - U-4): InlineAlert "Not everything fits before the end date: n tasks were left out." *Loading/error/populated* standard.
**Navigation.** Task topic chips link to Overview topic; section nav.
**Data.** `PLN-1..9`, `TOP-2`, `REC-1` (implicit), `CRS-3` (`target_date`). `PlanOut`/`TaskOut` field lists are not enumerated in `04` (U-4). Gate: T-405 + T-406.

### 11.10 Dialog catalogue
| Id | Dialog | Fields / content | Primary action | Notes |
|---|---|---|---|---|
| a | Add / edit subject | Title (required, 1-200), Code (optional, <= 50), Description (optional), Target date (optional), *edit only:* Status (Active / Archived), **Danger zone** | Create / Save | Edit includes "Delete subject..." which opens dialog g |
| b | Add / edit topic | Title (required, 1-200), Description, Parent topic (Select, excludes itself and descendants), Prerequisites (checkbox list of other topics, max 10), *edit only (non-default):* **Delete topic...** | Add / Save | Save = `TOP-1`/`TOP-4` then `TOP-6` if prerequisites changed; if the second call fails the dialog stays open and states which part saved |
| c | Upload PDF | As 11.3 | Upload | Stays open on error |
| d | New quiz | As 11.5 | Generate | |
| e | Create plan | As 11.9 | Create plan | Widest dialog (720 px) |
| f | Your data | The notice of `07` section 9 in plain language: what is sent to the AI provider (questions, short excerpts), what is not (whole files, embeddings), that data is stored on this computer, and how deletion works | Close | Reachable from Preferences and the composer line |
| g | Delete subject | States what is removed: topics, materials and their files, conversations, quizzes, attempts, progress and plans - "This cannot be undone." Requires typing the subject's name | Delete subject (destructive; disabled until the name matches) | Then navigate to My subjects + toast |
| h | Delete topic | Plain confirm; on `topic_not_empty` a second state lists counts (client-derived) and offers **Delete topic and its contents** (`?cascade=true`, typed confirmation of the topic name) | Delete | |
| i | Delete material | "Delete 'Unit 3 notes'? Its text is removed from search. Questions already generated from it stay, and answers that cited it will show the source as unavailable." | Delete material | |
| j | Delete conversation / quiz / task / plan | One sentence stating what is removed | Delete | Quiz: "its attempts are removed too" |
| k | Adjust plan | As 11.9 | Adjust | |
| l | Conversations (compact) | Conversation list | - | |
| m | Question map (compact) | QuestionMap | - | |

### 11.11 Not found and system states
- **Not found** (`h1` "Not found"): "This page does not exist, or the subject is not yours." + **Go to My subjects**.
- **Server unreachable / database unavailable:** full-region InlineAlert, **Try again**, no other chrome changes.
- **First launch / API not running** is a developer concern and is documented in `10`, not designed here.

## 12. Essential user journeys

For each journey: trigger, steps (UI -> API), success, and the edge states the UI MUST handle.

**J1 - Set up a subject.** My subjects -> Add subject (`CRS-1`) -> lands on Overview (a `General` topic exists) -> Add topic(s) (`TOP-1`). *Edge:* duplicate title (409) inline; cancel leaves nothing created.
**J2 - Add study material.** Materials -> Upload PDF (choose topic) -> `MAT-1` 202 -> row appears -> stepper advances via polling -> `ready`. *Edge:* wrong type/oversize/duplicate (inline in dialog); failure after upload (`failed` + mapped reason + Reprocess); leaving the page mid-processing (processing continues server-side; returning resumes polling); server restart (row may sit in `processing`; the learner can Reprocess).
**J3 - Ask a grounded question.** Study Partner -> choose scope -> type question -> Send -> pending -> answer with sources -> open a citation to read the snippet. *Edge:* not covered (offer scope change or general knowledge); retrieval worked but nothing cited ("Also searched, not used"); provider failure; rate limit; deleted material (source shows "no longer available").
**J4 - Practise with a quiz.** Quizzes -> New quiz -> generating -> Start attempt -> answer questions -> Review -> Submit -> results with review and estimate update. *Edge:* generation fails or yields too few questions; leave and resume; reload mid-attempt (answers restored); double submit.
**J5 - Decide what to study.** Progress -> read mastery (with evidence) -> Refresh recommendations -> act (Practise / Open materials). *Edge:* no attempts; all strong; low confidence shown as "Early estimate"; model estimate disclosure.
**J6 - Plan and follow through.** Study plan -> Create plan -> see tasks by day -> mark done -> later Adjust plan. *Edge:* one active plan only (open existing); overdue tasks; insufficient time warning; `nothing_to_plan`.
**J7 - Switch theme / collapse sidebar.** Preferences -> choose theme (applies instantly, persists); collapse sidebar (persists). *Edge:* storage blocked (applies for the session).
**J8 - Remove content.** Delete material/topic/subject with consequence text and (for subjects) typed confirmation; focus lands on a sensible element afterwards (the list heading) and a toast confirms.

## 13. Accessibility and keyboard interaction

### 13.1 Standards and baseline
Target **WCAG 2.2 AA** for every screen in both themes. Mandatory: one `h1` per page and a logical heading order; landmarks (section 5.1); skip link as the first focusable element; visible focus on every interactive element (`:focus-visible`, 2 px `--focus-ring`, 2 px offset, never removed; a focus ring is never clipped by `overflow`); text contrast and non-text contrast per section 6.2; reflow at 320 px; text spacing overrides tolerated (no fixed-height text containers); target size per section 6.4; status never by colour alone (P-6); `lang="en"` on `<html>`; page titles per route; consistent navigation and identification across pages; no content flashes more than three times per second (no flashing content exists).

### 13.2 Semantics and announcements
- Dialog and drawer: native `<dialog>` (modal), labelled by its `h2`; background inert; focus returns to the invoker.
- Live regions: `#live-polite` for route changes, "Answer received...", poll-driven status changes (one message per change), recommendation refresh; `#live-assertive` (`role="alert"`) for errors that need immediate attention. Toasts follow section 9.1. Live regions are not re-announced on every poll cycle.
- Forms: label association, hints and errors via `aria-describedby`, `aria-invalid`, `autocomplete` where applicable; error summary on multi-field failures.
- Lists are real lists; the index, the topic tree, sources and plan days use `<ul>/<ol>` and headings. The topic tree is **not** an ARIA `tree` (it uses disclosure buttons with `aria-expanded` inside nested lists, so ordinary Tab/Enter/Space works).
- Charts: `role="img"` with a text alternative and a data Disclosure; the same facts are always available as text in the row/list next to the chart.
- Icon-only controls have accessible names; decorative SVGs are `aria-hidden`.
- Busy regions use `aria-busy="true"` during loading.

### 13.3 Keyboard map
No global single-key shortcuts exist (they conflict with assistive technology). Behaviour is native unless stated.

| Context | Keys | Behaviour |
|---|---|---|
| Anywhere | `Tab` / `Shift+Tab` | Logical DOM order; skip link first |
| Sidebar | `Enter`/`Space` on collapse button | Toggles collapsed state; focus stays on the button |
| Drawer / dialog / popover | `Esc` | Closes, focus returns to invoker |
| Dialog | `Tab` | Cycles within the dialog (native trap) |
| Section navigation | `Tab`, `Enter` | Links; active item scrolled into view on focus |
| Radio groups, Segmented | `Arrow` keys | Move and select (native) |
| Quiz options | `Arrow Up/Down` | Move selection within the question (native radios); `Space` selects when focus-only; `Tab` leaves the group to the footer controls |
| Quiz footer | `Enter` on Previous/Next/Review | Navigate; focus moves to the new question's legend after Next/Previous |
| Study Partner composer | Desktop: `Enter` sends, `Shift+Enter` new line; Touch/mobile (`pointer: coarse`): `Enter` new line, `Ask` button sends; `Shift+Tab` back to scope/mode controls | Respects IME composition and prevents duplicate in-flight submissions |
| Citation marker | `Enter`/`Space` | Opens and focuses the matching source |
| Disclosure | `Enter`/`Space` | Toggle (native `details`) |
| Task checkbox | `Space` | Toggle done |
| Topic disclosure | `Enter`/`Space` | Expand/collapse, `aria-expanded` updated |

### 13.4 Testing requirements
Keyboard-only pass of every journey (J1-J8); screen-reader smoke test (NVDA with Firefox or Edge on Windows) for dialogs, quiz, Study Partner turns and polling announcements; forced-colours pass; 200% text zoom and 320 px reflow pass; `prefers-reduced-motion` pass; automated checks are optional and **must not introduce a dependency** (browser DevTools audits are acceptable).

## 14. Motion

- Purposeful only: motion explains a state change (something appeared, closed, or is busy). Everything else is instant.
- Properties: `opacity`, `transform`, `background-color`, `border-color`, `color` only - never `width`, `height`, `top/left`, `box-shadow` or `all`.
- One easing: `cubic-bezier(0.2, 0, 0, 1)`. Durations: **120 ms** hover/press; **180 ms** dialog (opacity + 4 px translate), drawer (translateX), popover (opacity), toast (opacity + translate). Sidebar collapse, route changes, list updates, skeletons, charts and tab changes have **no animation**.
- The only repeating animation is the BusyIndicator (0.9 s linear rotation, 16 px) and only while an operation is in flight.
- `@media (prefers-reduced-motion: reduce)`: all transitions become instant (`0.01ms`), the BusyIndicator becomes a static ring with adjacent text, and no scroll animation is used (`scroll-behavior: auto`).
- No parallax, confetti, count-up numbers, shimmer, bounce, pulse, glow or hover-lift effects.


## 15. Data and API dependencies for displayed information

### 15.1 Displayed data and where it comes from
"Derived" means computed client-side from the listed fields only.

| Displayed information | Screen | Source (`04`) | Rule / derivation |
|---|---|---|---|
| Subject list, titles, codes, descriptions, target dates | My subjects, sidebar | `CRS-2` | Sidebar: `status=active`, `limit=100`, sorted by title |
| Topic / material / ready-material counts | My subjects, Overview | `CourseOut.counts` | Shown as given |
| Days until target date | Overview, plan defaults | `CourseOut.target_date` | Derived from the browser's local date |
| Topic tree, prerequisites | Overview, dialogs | `TOP-2?tree=true`, `TopicOut` | Prerequisite names resolved from the same payload |
| Per-topic material count | Overview | `MAT-2` (`limit=100`) | Derived by grouping on `topic_id`; "100+" when `total > 100` (U-9) |
| Material rows, statuses, stages, errors, page/passage counts, size | Materials | `MAT-2`, `MaterialOut` | `chunk_count` shown as passages |
| Study Partner turns, grounding, sources, snippets | Study Partner | `SP-3`, `SP-6` | `grounded`, `sources[].cited` as given |
| LLM available | Study Partner | `SYS-1.llm_configured`, `503 llm_not_configured` | |
| Quiz list/detail/questions | Quizzes, attempt | `QZ-2`, `QZ-3` | No answer keys before submission |
| Score, percentage, duration, review, topic breakdown | Results | `QZ-8`/`QZ-7` | As returned |
| Estimate before/after, estimator | Results | `QZ-8.mastery_update[]` | `estimator` mapped to "Baseline estimate"/"Model estimate" |
| Topic mastery %, status, confidence, attempts, estimator | Progress, Overview | `AN-2` (`mastery_score`, `status`, `confidence`, `attempts_count`, `estimator`) | Percentage = `round(100 * mastery_score)`; "Early estimate" when `confidence < 0.4` (the spec's `LOW_CONFIDENCE` bound, `06` section 10) |
| Weak topics, accuracy, last activity, answers | Progress, Overview | `AN-1` | `streak_days` not shown |
| Accuracy / mastery history | Progress | `AN-3` | COULD |
| Daily activity | Progress | `AN-4` | COULD |
| Model provenance (`dataset_source`) | Progress disclosure | `ML-2` | Shown only when `estimator = "ml_model"` appears |
| Recommendations, reasons, explanations | Progress | `REC-1` | `explanation` is server text rendered as plain text |
| Plan, tasks, progress | Plan | `PLN-2`, `PLN-3` | Overdue = pending and `due_date` before the browser's local date |
| Theme, sidebar state, attempt answers | Shell, attempt | `localStorage`/`sessionStorage` | Client-only; never sent to the API |
| User display name | Sidebar footer | `SYS-2` | |
| System status | Preferences, banner | `SYS-1` | |

### 15.2 Deliberately not displayed
`overall_percent` as a bare percentage (read as "course completion" although it measures *mastery coverage*, `06` section 9.3 - the counts "on track" and "not assessed" are shown instead); `streak_days` (undefined, invites gamification); `priority_score`/`score_components` (not meaningful to a learner); `similarity score` of sources; raw `error_code` strings; token counts and latency; mastery threshold lines in charts (not exposed by the API, U-7); any figure that would be a constant `0` merely because a feature is unbuilt.

### 15.3 Phase gates (when a UI element may exist)
Derived from `09` section 4; this document does not alter that plan.

| UI element | Exists after | Notes |
|---|---|---|
| Shell, theme, preferences, My subjects, Overview (structure, counts, topics) | T-106, T-109 | |
| Materials section (list, upload, processing) | T-204 and T-208 | The roadmap lists the Materials *list* in T-109 and the upload UI in T-208; exposing a list where nothing can become `ready` is misleading, so the section is linked when processing exists (U-2) |
| Study Partner (Ask) | T-206, T-208 | Summarise/Explain: T-207 |
| Quizzes, attempt, results | T-302, T-304 | Estimate update in results needs T-303 |
| Overview "at a glance" mastery items, Progress (mastery, next to study) | T-303, T-404, T-406 | Model provenance additionally T-402/T-403 |
| Study plan | T-405, T-406 | |
| Not exposed until gate | Section-nav items, routes, buttons | Absent, not disabled |

### 15.4 Why there is no global dashboard
Every capability is subject-scoped and `04` has no cross-subject endpoint, so a "home dashboard" could only show invented or summed figures. The Subject overview is the dashboard. A cross-subject view (for example "tasks due today across subjects") needs a new endpoint and is deferred (section 16).

## 16. MVP boundaries and deferred functionality

**In the MVP UI:** My subjects, Subject overview with topics, Materials (upload, processing states, manage), Study Partner (Ask; Summarise/Explain at SHOULD), Quizzes (generate, attempt, results), Progress (mastery, next to study; history and activity at COULD), Study plan, light/dark/system themes, collapsible sidebar, preferences popover.

**Explicitly deferred (MUST NOT be designed into the UI as if they exist):** collaboration, sharing, invitations, comments, roles, sign-in/registration/sign-out screens and account menus (Phase 8); global search and notifications; a cross-subject dashboard; streak/badge/points/leaderboard mechanics; in-browser PDF viewer and "jump to page" links; lecture/meeting intelligence (Phase 10); React (Phase 9); drag-and-drop upload and topic reordering; multi-file upload; OCR; flashcards, spaced-repetition UI and free-text questions; streaming answers; per-subject accent colours or icons; user-selectable accent colours or fonts; offline mode; mobile app; localisation (UI is English); printing styles beyond browser defaults; AI wording of plan tasks (`use_llm_wording`).

## 17. Implementation constraints for the vanilla stack

1. **Modules.** ES modules, no bundler. One `fetch` call site (`js/api.js`) that adds `Content-Type`, the `X-IntelliLearn-Client: web` header on state-changing requests (`07` section 5.1), parses the error envelope and throws a typed error. Pages are functions of `(state, api)` that return DOM nodes; no business rules in the UI (scoring, mastery, ranking and scheduling are server-side).
2. **File inventory.** `02` section 6 lists `css/{tokens,base,components,pages}.css`, `js/{config,api,state,router,charts,sanitize}.js`, `js/pages/*`, `js/ui/{toast,modal,form}.js`. This design needs additional shared UI modules (shell, icons, status/mastery marks, empty state, polling helper, `theme-init.js`). Adding frontend files is not a dependency change but it deviates from the listed layout; the amendment is recorded as U-1 and must be approved before implementation.
3. **Rendering.** Build DOM with `createElement`/`textContent`/`createElementNS`; templates are small helper functions (`h(tag, props, children)`). `innerHTML`, `outerHTML`, `insertAdjacentHTML` and `document.write` are **not used at all** (enforced by a grep check, which is simpler and safer than judging case by case). `renderMarkdownLite` is the only place that interprets markup in server text (`07` section 7.3), and it builds DOM nodes.
4. **State.** A tiny observable store (`state.js`) for the current subject, subject list, theme and sidebar state; fetched data is cached per route and revalidated on entry. Route changes cancel in-flight requests with `AbortController` and stop polling timers.
5. **Routing.** Hash router; every route has a loader, a renderer and a title. Unknown routes -> Not found.
6. **Native first.** `<dialog>`, `popover`, `<details>`, `inert`, `<progress>`, `<input type=date>`; no polyfills. Supported browsers: current and previous major versions of Chrome, Edge, Firefox and Safari.
7. **CSS.** Tokens in `tokens.css`; mobile-first; logical properties (`margin-inline`, `padding-block`); no `!important`; no CSS-in-JS; no framework utility classes; component styles in `components.css`, page-specific layout in `pages.css`. Avoid techniques that need support beyond the browsers above.
8. **Performance.** No layout shift from loading (skeleton dimensions equal content dimensions); no runtime font loading; SVG icons created once and cloned; list rendering for <= 100 rows without virtualisation; images: none besides the SVG mark.
9. **Formatting.** `Intl` APIs for dates, relative times and numbers.
10. **Errors.** A global handler maps thrown API errors to the presentations of section 10; unexpected exceptions show the generic error alert and are logged to the console without data content.

## 18. Security-driven rendering and CSP rules (`07` sections 7.2, 7.3)

- Served policy: `default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self' <API origin>; object-src 'none'; base-uri 'none'; frame-ancestors 'none'`. Consequences: **no inline `<script>`, no inline `<style>`, no `style="..."` attributes, no `on*=` handlers, no `javascript:` URLs, no third-party hosts**. CSSOM changes from script (`el.style.setProperty`, class toggles) are allowed; verify in the CSP smoke test.
- The theme pre-paint script is an external same-origin file (section 7).
- `<object>`/`<embed>`/`<iframe>` are forbidden (so the PDF cannot be previewed inline in the MVP).
- All server and LLM text is untrusted: titles, filenames, descriptions, answers, snippets, explanations, error messages. Links in rendered Markdown are limited to `http(s)` with `rel="noopener noreferrer"`.
- File names shown to the learner come from `original_filename`/`title` fields only; `storage_path` is never in any response and never displayed.
- The download link targets `MAT-7`; the link text is the title; `download` attribute is not relied on.
- Local storage holds only: `intellilearn.theme`, `intellilearn.sidebar`, and (session) `intellilearn.attempt.<id>`. No tokens, no secrets, no document text.
- The UI never displays or logs API keys or environment values; `config.js` contains `API_BASE_URL` only.

## 19. Visual quality and implementation acceptance criteria

### 19.1 Criteria (each is verifiable by inspection or test)
**Structure and navigation**
- AC-D-01 The shell matches section 5 at the three test widths; section navigation appears only inside a subject and contains only gated items; there is no placeholder or disabled link to an unbuilt destination.
- AC-D-02 Sidebar collapse persists across reloads; below 1024 px the drawer opens, traps focus, closes with `Esc`, and returns focus.
- AC-D-03 Breadcrumb, `document.title` and `h1` agree on every route; route changes move focus to the `h1`.

**Themes and tokens**
- AC-D-04 Light, Dark and System work on every screen; the explicit choice persists (`intellilearn.theme`) and applies before first paint (no visible flash when reloading in either explicit theme); System follows the OS without JavaScript and changes live.
- AC-D-05 No colour, size, spacing or radius literal appears in component CSS outside `tokens.css` (grep check), and the contrast table of section 6.2 is still true for the shipped values.
- AC-D-06 No gradient, glow, glassmorphism, coloured shadow, emoji, or nested panels exist anywhere (visual and grep review).
- AC-D-07 In forced-colours mode every screen remains operable, with visible focus and status text.

**States and data honesty**
- AC-D-08 Every region that loads data implements loading, empty, error and populated states; every asynchronous object shows its real state; no spinner appears without a named state.
- AC-D-09 Every number and label on screen traces to section 15.1; no figure is a constant, placeholder or fixture; unbuilt features are absent.
- AC-D-10 Materials show the real four-stage processing sequence and each failure code shows its mapped message and the correct actions.
- AC-D-11 Every grounded answer shows its sources; every ungrounded answer shows "Not based on your materials"; a not-covered response shows the NotCoveredNotice; a failed question shows "Not answered" with a retry.
- AC-D-12 The quiz page contains no answer key and no explanation before submission (inspect DOM and network); results show "Your answer" and "Correct answer" as text as well as marks.
- AC-D-13 Every mastery figure is accompanied by its evidence line; low-confidence estimates are labelled "Early estimate"; model-based estimates disclose their data provenance.
- AC-D-14 Destructive actions use dialogs that state consequences; subject deletion requires typing the name; there is no `window.alert/confirm/prompt`.

**Responsive**
- AC-D-15 No horizontal page scroll at 320, 390, 768, 1024 and 1440 px; touch targets are >= 44 px on compact layouts; text remains readable at 200% zoom and content reflows at 400% zoom (320 px equivalent).

**Accessibility**
- AC-D-16 Every journey J1-J8 is completable with the keyboard alone; every control has a visible focus indicator; dialogs trap and restore focus; live announcements fire for route change, answer received, status change, and recommendation refresh.
- AC-D-17 Colour is never the only status signal (greyscale check); contrast meets section 6.2.
- AC-D-18 `prefers-reduced-motion` removes all transitions and the busy rotation.

**Security and stack**
- AC-D-19 Zero console errors and zero CSP violations during J1-J8; no `innerHTML`/`outerHTML`/`insertAdjacentHTML` usage anywhere in `frontend/` (grep); `node --test` XSS corpus for `sanitize.js` passes (`SEC-8`); no requests leave the application origin.
- AC-D-20 No React, Next.js, Bootstrap, Tailwind, CDN, web-font or icon-library asset is present; no new dependency was added for visual reasons.

### 19.2 Verification procedure (screenshots, required before a UI task is closed; `AGENTS.md` item 3)
Capture each **screen x state** below at **1440x900**, **768x1024** and **390x844**, in **Light and Dark**: My subjects (empty, populated); Overview (populated, empty tree); Materials (empty, mixed statuses incl. processing and failed, upload dialog with an error); Study Partner (empty, grounded answer with open source, not-covered, failure, pending); Quizzes (list with generating/failed/ready); Attempt (question, review step); Results (with incorrect answers); Progress (no attempts, populated with recommendations, low-confidence estimate); Plan (no plan, plan with overdue task); every dialog once; sidebar collapsed; drawer open. Additionally check 320 px, 200% text zoom, and forced-colours once per screen. Screenshots show **real data produced by the running application**, not mock-ups.

### 19.3 Distinctiveness and anti-slop gate (design review)
A reviewer answers **yes** to all of:
1. *Swap test:* if this screen were placed in another product, would it look wrong (it carries this product's citations, mastery glyphs, evidence lines, real processing stages)?
2. *Accent test:* with the accent colour removed, is the hierarchy still clear?
3. *One-primary test:* at most one accent-filled control in the viewport?
4. *Box test:* no card inside a card; no icon in a coloured circle; no metric tiles; no centred hero; no three-equal-cards row?
5. *Honesty test:* is every figure real and every estimate qualified?
6. *Copy test:* is the text specific (no "supercharge", "seamless", "AI-powered", exclamation marks, greeting headlines)?
7. *Motion test:* is every animation explaining a state change?
8. *Default test:* were palette, fonts and spacing chosen by these tokens, not left at framework or browser defaults?
Any "no" blocks closing the task.

## 20. Open dependencies and unresolved decisions

None of these is silently decided; each has a stated default so the design stays implementable.

| Id | Item | Why it matters | Default assumed in this document | Owner |
|---|---|---|---|---|
| U-1 | `02` section 6 lists a smaller frontend file set than this design needs (shell, icons, marks, empty state, polling helper, `theme-init.js`) | `AGENTS.md` requires the layout to match `02` | Add the files; amend `02` section 6 (change-log entry) before T-109 | Student / architecture owner |
| U-2 | The roadmap puts the Materials *list* in T-109 and *upload + status polling* in T-208 | A list where nothing can become `ready` misleads; upload without processing is a dead end | Link Materials when T-204 + T-208 are done (section 15.3) | Student |
| U-3 | `QZ-8`/`QZ-7` return `source_chunk_ids` but no material title/pages | Results cannot show where a question came from; the design principle P-1 is unmet for quizzes | Omit source lines; request an API addition (`sources[]` with material title and pages) | Student (needs approval, `AGENTS.md`) |
| U-4 | `PlanOut`/`TaskOut` field lists, the `warnings` object (`06` section 11) and the quiz `error_code` field (`03` `quiz_error_code`) are not enumerated in `04` | Plan screen cannot be fully specified against fields | Render warnings only when present; implement against the real schema when T-405 defines it | Agent at T-405 |
| U-5 | `01` section 7 says source cards link to `file#page=N`, but `MAT-7` serves attachments and CSP forbids embedding | The promised page-jump cannot work | Page ranges as text; no in-browser viewer; a future inline viewer needs a security decision | Student |
| U-6 | Upload size/page limits (`MAX_UPLOAD_MB`, `MAX_PDF_PAGES`) are server settings, not in any API response | The UI cannot state or pre-check the limit without hard-coding | Do not state numbers; rely on `file_too_large`; optionally expose limits via `SYS-1` | Student |
| U-7 | Mastery thresholds (`MASTERY_WEAK/STRONG_THRESHOLD`) are not exposed | Threshold lines in charts would require hard-coding | Use server `status`; no threshold lines | - |
| U-8 | `streak_days` has no definition | A streak display could mislead or manipulate | Not displayed | Student |
| U-9 | `MAT-2` limit 100 vs per-topic material counts | Counts wrong beyond 100 materials | Show "100+" | - |
| U-10 | Repeated attempts of the **same** questions may inflate mastery (the spec counts every answer) | Honesty of estimates (P-2) | UI offers "Start new attempt"; no warning copy; flag to the ML owner whether repeats should be weighted | Student / ML owner |
| U-11 | Archive semantics and list ordering are unspecified (`CRS-4` accepts `status`, `CRS-2` has no sort parameter; the API does not make archived subjects read-only) | Archive could be misleading | Archive only hides from the index/sidebar; sorting done client-side | Student |
| U-12 | `AGENTS.md` uses "P0/P1"; `01`/`09` use MUST/SHOULD/COULD | Ambiguous priority language | **Resolved:** Treat P0 = MUST, P1 = SHOULD; COULD is below P1 | Student |
| U-13 | The anti-slop benchmark was applied from publicly available summaries of the Unslop philosophy, not from a vetted copy of its full text | The challenge review may use stricter or different criteria | Section 19.3 is the working gate; refine after the independent challenge | Reviewer |
| U-14 | Failed Study Partner questions remain in history after a retry; no endpoint removes a single message | Clutter | Keep, labelled "Not answered" | - |
| U-15 | Paper-toned light theme with a violet accent is a combination that many generated interfaces share | Distinctiveness must come from section 2.4, not palette | Keep per the brief; judge on real screenshots (section 19.3 test 1) and revisit the accent only if the review finds the interface generic | Reviewer |
| U-16 | LLM provider (D-01) | Affects copy such as "the configured AI provider" and privacy dialog text | **Resolved (D-01):** Groq (`openai/gpt-oss-120b` primary, `openai/gpt-oss-20b` fallback; `FakeLLMProvider` for offline dev/tests). Privacy copy reflects active provider without exposing keys | Student |
