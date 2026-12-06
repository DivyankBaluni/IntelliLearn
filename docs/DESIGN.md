# IntelliLearn — Frontend Design Specification (`DESIGN.md`)

| | |
|---|---|
| **Status** | Proposed Design Specification v1.0 — Pending Final Review (6 Dec 2026) |
| **Authoritative for** | Visual identity, Light/Dark colour tokens, typography, spacing, hybrid navigation, responsive layout, component specs, states, motion, accessibility, and screen blueprints |
| **Constraints** | Vanilla HTML5, CSS3, ES modules; zero third-party CDNs/frameworks (`02` §5, `07` §11); strict CSP & zero `.innerHTML` (`07` §7.2–7.3) |

---

## 1. Product Design Philosophy

IntelliLearn is a **personal adaptive study workspace** where a student organises their own subjects, uploads study PDFs, explores topics, studies with a grounded AI partner, practises with deterministic quizzes, and tracks topic mastery.

- It is **not** a course marketplace, instructor administration portal, or generic analytics dashboard.
- **Data integrity in the UI:** Never invent or hardcode topic counts, progress percentages, mastery scores, material counts, or analytics. Only display metrics backed by live `/api/v1` responses; omit or hide unavailable metrics until their backend feature exists.
- **Progressive exposure:** Expose navigation only for features that are actually implemented in the current phase. Never render clickable placeholder links for unbuilt phases.

---

## 2. Visual Identity & Design Principles

- **Character:** Calm, academic, thoughtful — quiet chrome that prioritises reading, comprehension, and problem-solving.
- **World:** Notebook paper, ink, and marginalia (warm paper Light theme; warm-graphite Dark theme).
- **Signature detail:** A quiet 8 px semantic mastery/status dot paired with a text label (`ready`, `processing`, `failed`, `strong`, `developing`, `weak`, `unassessed`), and 1 px hairline borders.
- **Moments of richness:** Grounded Study Partner answers with page-cited source cards (Phase 2) and clean hand-written SVG mastery/accuracy charts (Phase 4) — never decorative chrome.

---

## 3. Light & Dark Colour Systems (WCAG 2.1 Verified)

Both themes use warm-tinted neutrals and a **restrained lavender/violet accent**.
- **Theme modes:** `system` (default; tracks OS `prefers-color-scheme`), `light` ("Paper"), and `dark` ("Ink Graphite"). Explicit `light` or `dark` preferences override `system` mode.
- **Persistence & pre-paint application:** Preference persists across reloads in `localStorage` (`intellilearn.theme`: `"light" | "dark" | "system"`). A small blocking external `'self'` script in `<head>` (CSP-compliant, no inline script) resolves the effective theme and sets `data-theme="light" | "dark"` on `<html>` before first paint to prevent a flash of unstyled or wrong-theme content.

### 3.1 Token Table

| Token | Light ("Paper") | Dark ("Ink Graphite") | Role |
|---|---|---|---|
| `--bg-sidebar` | `#f2efe9` | `#121110` | Persistent left sidebar |
| `--bg-canvas` | `#f8f6f2` | `#171614` | Main viewport background |
| `--bg-surface` | `#ffffff` | `#1e1d1a` | Cards, panels, modals |
| `--bg-raised` | `#ebe7df` | `#272521` | Hover rows, inputs, active nav row |
| `--border-hairline` | `rgba(28, 25, 23, 0.09)` | `rgba(239, 234, 224, 0.09)` | 1 px quiet borders |
| `--border-strong` | `rgba(28, 25, 23, 0.18)` | `rgba(239, 234, 224, 0.18)` | Input focus borders, active dividers |
| `--text-primary` | `#1c1917` | `#efeae0` | Headings, body, primary labels |
| `--text-secondary` | `#57534e` | `#a8a29e` | Descriptions, secondary copy |
| `--text-muted` | `#6d665f` | `#8e8880` | Counts, timestamps, meta |
| `--accent` | `#5b46b5` | `#b4a2f8` | Primary buttons, links, active indicator, primary chart series |
| `--accent-hover` | `#4c389f` | `#c5b6fa` | Hover state on `--accent` |
| `--accent-ink` | `#ffffff` | `#171614` | Text/icon on `--accent` fill |
| `--accent-soft` | `rgba(91, 70, 181, 0.10)` | `rgba(180, 162, 248, 0.14)` | Selected navigation tint |
| `--focus-ring` | `#5b46b5` | `#b4a2f8` | `2px` `:focus-visible` outline (`2px` offset) |
| `--success` | `#15803d` | `#4ade80` | `ready`, `strong` mastery, positive |
| `--success-soft` | `rgba(21, 128, 61, 0.12)` | `rgba(74, 222, 128, 0.14)` | Semantic success surface |
| `--warn` | `#a16207` | `#fbbf24` | `processing`, `uploaded`, `developing` |
| `--warn-soft` | `rgba(161, 98, 7, 0.12)` | `rgba(251, 191, 36, 0.14)` | Semantic warn surface |
| `--danger` | `#b91c1c` | `#f87171` | `failed`, `weak`, destructive actions |
| `--danger-soft` | `rgba(185, 28, 28, 0.10)` | `rgba(248, 113, 113, 0.14)` | Semantic danger surface |

### 3.2 Contrast Validation (Computed WCAG 2.1 Ratios)

| Pair | Light Ratio | Dark Ratio | Standard |
|---|---|---|---|
| `--text-primary` on `--bg-canvas` | `16.20:1` | `15.08:1` | AAA |
| `--text-secondary` on `--bg-surface` | `7.63:1` | `6.68:1` | AA/AAA |
| `--text-muted` on `--bg-surface` | `5.65:1` | `4.80:1` | AA |
| `--accent-ink` on `--accent` | `7.03:1` | `8.15:1` | AAA |
| `--accent` link on `--bg-canvas` | `6.51:1` | `8.15:1` | AA/AAA |
| `--accent` link on `--bg-surface` | `7.03:1` | `7.60:1` | AAA |
| `--success` on `--bg-surface` | `5.02:1` | `9.67:1` | AA/AAA |
| `--warn` on `--bg-surface` | `4.92:1` | `10.10:1` | AA/AAA |
| `--danger` on `--bg-surface` | `6.47:1` | `6.09:1` | AA |

### 3.3 Chart Series Palette (Phase 4+)
- **Primary series:** `--accent` (`#5b46b5` light / `#b4a2f8` dark).
- **Secondary / comparison series:** `--text-muted` or neutral slate (`#78716c` / `#a8a29e`).
- **Threshold / target lines:** `--success` (`MASTERY_STRONG_THRESHOLD`) and `--danger` (`MASTERY_WEAK_THRESHOLD`) as subtle 1 px dashed lines.

---

## 4. Typography

- **Zero external font CDNs** (`docs/07_SECURITY.md` §11):
  - `--font-sans`: `"Segoe UI Variable", "Segoe UI", system-ui, -apple-system, sans-serif`
  - `--font-mono`: `ui-monospace, "Cascadia Code", Consolas, monospace`
- **Weights:** `400` (body/meta), `500` (buttons/nav/section headings), `600` (page titles only). Never `700–900`.
- **Rules:** Sentence case everywhere (no `UPPERCASE` tracked labels), no italic emphasis, `font-variant-numeric: tabular-nums` on all counts, percentages, and table figures.

| Role | Size | Line Height | Weight |
|---|---|---|---|
| Page title (`h1`) | `24px–28px` (`1.5rem–1.75rem`) | `1.2` | `600` |
| Section heading (`h2`) | `18px` (`1.125rem`) | `1.3` | `500` |
| Body / nav items | `14px–15px` (`0.875rem–0.9375rem`) | `1.55` | `400` (`500` active) |
| Meta / counts / captions | `12px` (`0.75rem`) | `1.35` | `400` |

---

## 5. Spacing, Sizing & Radii

- **4 px scale only:** `4, 8, 12, 16, 20, 24, 32, 48` px.
- **Grouping:** `4–8px` within a list/control group; `16px` between sibling cards; `32px` between page sections.
- **Nested radii:** Panels/modals `16px`, cards `12px`, buttons/inputs/list rows `8px`, badges/keycaps `4px` (`inner = outer - padding`).

---

## 6. Hybrid Navigation Architecture

- **Global Navigation (Persistent Left Sidebar):**
  - Width `248px` expanded / `64px` collapsed (persisted in `localStorage`); overlays as a drawer below `900px`.
  - Header: Wordmark `IntelliLearn` + simple geometric SVG mark (no gradients/sparkles) + collapse button.
  - Primary items: `My Subjects` (`#/courses`).
  - Footer: Light/Dark theme toggle, seeded user name (`Student`), and quiet privacy-info popover trigger (replaces permanent top banner).
- **Subject-Specific Navigation:**
  - Appears in the sidebar under `Current subject` (only when viewing `#/courses/:id*`) **and** as contextual tabs in the main column (`Overview & Topics`, `Materials`; later phases add `Study Partner`, `Quizzes`, `Analytics`, `Study Plan` only as each phase ships).
  - The global sidebar must **never** render an unlimited nested topic or material tree; detailed topic hierarchies and material lists belong inside the selected subject workspace (`#/courses/:id*`).
- **Contextual Top Bar (`56px` height):**
  - Left: Mobile drawer trigger (`< 900px`) + breadcrumb trail (`My Subjects / <Subject> / <Section>`).
  - Right: Client-side filter/search input (where applicable) + single primary CTA button for the active view.

---

## 7. Responsive Layout Rules

- **Desktop (`>= 1024px`):** Persistent collapsible sidebar + fluid main column (`max-width: 1360px`, `24px–32px` horizontal padding); 2–3 column subject grid.
- **Tablet (`640px–1023px`):** Off-canvas drawer sidebar, 2-column subject grid, wrapping subnav.
- **Mobile (`360px–639px`):** Off-canvas drawer sidebar, single-column stacked cards/rows, `44px` minimum touch targets, `>= 12px` minimum text size, zero horizontal overflow.

---

## 8. Component Specifications

- **Icons:** Inline 16 px / 18 px SVGs (`stroke="currentColor"`, `stroke-width="1.5"`) created via `document.createElementNS`; zero emoji, zero external icon libraries.
- **Buttons:** `36px` default height (`32px` compact), `8px` radius. At most one `--accent` primary button per view; secondary buttons use `--bg-raised` + `--border-hairline`.
- **Cards & List Rows:** `1px solid var(--border-hairline)`, `--bg-surface`, zero glow or colored shadow.
- **Modals:** Used for focused creation forms and **destructive confirmations** (no `window.confirm` / `window.alert`). Traps/restores focus to trigger on close; `Escape` and backdrop click close cleanly.
- **Toasts:** Bottom-right stack (`max 3`), `--bg-surface` + 3 px semantic left border, shows short `request_id` ref on API errors, auto-dismisses after `5s` with manual dismiss button.

---

## 9. Empty, Loading, Error & Populated States

- **Loading:** Calm skeleton/placeholder blocks matching the target layout height (no layout shift).
- **Empty:** Quiet block with a simple line-art SVG icon, one plain sentence explaining the next step, and one primary action button (`Add subject`, `Upload PDF`).
- **Error:** Inline alert panel with `--danger` hairline, human-readable message mapped from `error.code`, `request_id` reference, and `Retry` action on idempotent reads.
- **Populated:** Tabular counts, semantic status dot + text label, consistent row actions.

---

## 10. Interaction & Motion Standards

- Transition only `background-color`, `border-color`, `color`, `opacity`, and `transform` (never `width`, `height`, or `all`).
- Single easing curve: `cubic-bezier(0.2, 0, 0, 1)`; durations `120ms` (hover/press) and `180ms` (modal/drawer).
- Zero looping/pulsing animations. `@media (prefers-reduced-motion: reduce)` reduces all durations to `0.01ms`.

---

## 11. Accessibility Requirements

- Semantic landmarks: `<aside>`, `<header>`, `<nav aria-label="...">`, `<main id="app-root">`.
- `aria-current="page"` on active nav links; `aria-expanded` on sidebar/drawer toggles.
- Visible `2px` `--focus-ring` via `:focus-visible`.
- `>= 4.5:1` text contrast in both themes; colour never used as the sole status signal.
- Keyboard-operable modals, drawers, and interactive controls (`Escape`, `Tab`, `Enter`).

---

## 12. Screen-by-Screen Blueprints (Phase 1 Scope)

1. **`#/courses` (`My Subjects`):**
   - Top bar: `My Subjects` + client-side search filter + `Add subject` CTA.
   - Grid of subject cards (`title`, optional `code` badge, clamped `description`, tabular `topics · materials · ready` counts, `Overview` & `Materials` links, `Delete` confirmation modal).
2. **`#/courses/:id` (`Subject Overview & Topics`):**
   - Breadcrumb: `My Subjects / <Subject>`, CTA: `Add topic`.
   - Summary row backed strictly by `CRS-6` (`GET /api/v1/courses/{course_id}/progress` -> `{topics_total, topics_mastered, topics_unassessed, materials_ready, materials_total, tasks_completed, tasks_total, overall_percent}`):
     - **Currently supported in Phase 1:** `topics_total` and `materials_total` (live counts from `topics` and `materials`).
     - **Dependent on future phases (hide or omit in Phase 1 until active, never fabricate):** `materials_ready` (Phase 2 `T-204` ingestion), `topics_mastered`, `topics_unassessed`, and `overall_percent` (Phase 2 ready materials + Phase 3 `T-303` quiz mastery), and `tasks_completed` / `tasks_total` (Phase 4 `T-405` study planner).
   - Hierarchical topic tree with subtle indent lines, prerequisite count meta, and delete/cascade confirmation modal.
3. **`#/courses/:id/materials` (`Materials`):**
   - Breadcrumb: `My Subjects / <Subject> / Materials`.
   - Upload panel (PDF file input, topic select, optional title, `Upload PDF` button with size/type hint).
   - Materials list (title, topic label, status dot + label, mono file size & page count, `Download` link, `Delete` confirmation modal).

*(Phases 2–4 screens — Study Partner, Quizzes, Analytics, Study Plan — will extend these same tokens and layout rules when their respective roadmap tasks are authorised.)*

---

## 13. Anti-Patterns & Prohibited Design Shortcuts

- No React, Next.js, Bootstrap, Tailwind, or third-party CSS/JS/font/icon CDNs.
- No `.innerHTML` with dynamic/server data (`docs/07_SECURITY.md` §7.3).
- No purple-to-blue gradients, neon borders, glassmorphism, glowing pills, floating blobs, or emoji icons.
- No `MVP`/`Beta`/`AI-powered` hype badges, greeting headlines, or exclamation marks in UI copy.
- No fake/placeholder metrics, mock progress bars, or clickable links to unbuilt features.
- No `window.confirm` or `window.alert`.

---

## 14. Design Acceptance Criteria

1. Both Light ("Paper") and Dark ("Ink Graphite") themes render cleanly with `localStorage` persistence and verified `>= 4.5:1` text contrast.
2. Hybrid navigation (collapsible sidebar + contextual top bar + mobile drawer `360px+`) works without horizontal overflow.
3. Zero console errors, zero CSP violations, zero `.innerHTML` usage, and `node --test` (`SEC-8`) passes.
4. All visible counts and statuses come strictly from `/api/v1` responses; no unbuilt features are linked.
5. Visual screenshots in both Light and Dark themes (desktop & mobile) are reviewed before closing UI tasks.
