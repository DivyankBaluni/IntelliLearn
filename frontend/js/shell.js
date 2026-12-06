import { api } from "./api.js";
import { icon, productMark } from "./icons.js";
import { clearEl, el } from "./sanitize.js";
import { getState, setState } from "./state.js";
import { closeModal, openModal } from "./ui/modal.js";

const SIDEBAR_KEY = "intellilearn.sidebar";
const THEME_KEY = "intellilearn.theme";
const MAX_SIDEBAR_SUBJECTS = 12;

let drawerOpen = false;
let prefsOpen = false;

function readStorage(key, fallback) {
  try {
    return localStorage.getItem(key) || fallback;
  } catch {
    return fallback;
  }
}

function writeStorage(key, val) {
  try {
    if (val === null) {
      localStorage.removeItem(key);
    } else {
      localStorage.setItem(key, val);
    }
  } catch {
    /* ignore */
  }
}

export function getThemePreference() {
  const raw = readStorage(THEME_KEY, "system");
  return raw === "light" || raw === "dark" ? raw : "system";
}

export function setThemePreference(mode) {
  if (mode === "light" || mode === "dark") {
    document.documentElement.setAttribute("data-theme", mode);
    writeStorage(THEME_KEY, mode);
  } else {
    document.documentElement.removeAttribute("data-theme");
    writeStorage(THEME_KEY, "system");
  }
}

function isSidebarCollapsed() {
  return readStorage(SIDEBAR_KEY, "expanded") === "collapsed";
}

function setSidebarCollapsed(collapsed) {
  writeStorage(SIDEBAR_KEY, collapsed ? "collapsed" : "expanded");
  const shell = document.getElementById("app-shell");
  if (shell) {
    shell.classList.toggle("is-sidebar-collapsed", collapsed);
  }
}

export function closeDrawer() {
  drawerOpen = false;
  const sidebar = document.getElementById("app-sidebar");
  const backdrop = document.getElementById("shell-backdrop");
  const menuBtn = document.getElementById("topbar-menu-btn");
  if (sidebar) sidebar.classList.remove("is-open");
  if (backdrop) backdrop.hidden = true;
  if (menuBtn) menuBtn.setAttribute("aria-expanded", "false");
}

function openDrawer() {
  drawerOpen = true;
  const sidebar = document.getElementById("app-sidebar");
  const backdrop = document.getElementById("shell-backdrop");
  const menuBtn = document.getElementById("topbar-menu-btn");
  if (sidebar) sidebar.classList.add("is-open");
  if (backdrop) backdrop.hidden = false;
  if (menuBtn) menuBtn.setAttribute("aria-expanded", "true");
}

function subjectMonogram(subject) {
  if (subject.code && subject.code.trim()) {
    return subject.code.trim().slice(0, 3).toUpperCase();
  }
  return (subject.title || "S").trim().slice(0, 2).toUpperCase();
}

function openPrivacyDialog(health) {
  const providerNote = health?.llm_configured
    ? "Questions and short retrieved excerpts from your uploaded PDFs are sent to the configured Groq AI provider only when you ask a Study Partner question."
    : "No external AI provider is currently configured; uploaded PDFs stay on this machine.";

  openModal({
    title: "Your data & privacy",
    content: el(
      "div",
      { className: "stack-sm" },
      el(
        "p",
        {},
        "IntelliLearn is a single-user local study workspace. Your uploaded PDFs, extracted chunks, and search indexes are stored locally on this machine.",
      ),
      el("p", {}, providerNote),
      el(
        "p",
        { className: "text-muted" },
        "API keys and credentials are never sent to the browser. Deleting a subject or material permanently removes its database records, PDF file, and vector index.",
      ),
      el(
        "div",
        { className: "modal__actions" },
        el("button", { type: "button", className: "btn btn--primary", onClick: closeModal }, "Done"),
      ),
    ),
  });
}

function renderPreferencesPopover(anchorBtn, health) {
  const existing = document.getElementById("prefs-popover");
  if (existing) {
    existing.remove();
    prefsOpen = false;
    anchorBtn.setAttribute("aria-expanded", "false");
    return;
  }

  prefsOpen = true;
  anchorBtn.setAttribute("aria-expanded", "true");
  const currentTheme = getThemePreference();
  const statusText = health
    ? `v${health.version} · ${health.status === "ok" ? "System ok" : "System degraded"}`
    : "Status unavailable";

  const makeThemeOption = (value, labelText) => {
    const radio = el("input", {
      type: "radio",
      name: "il-theme",
      value,
      checked: currentTheme === value,
      onChange: () => setThemePreference(value),
    });
    return el("label", { className: "prefs-radio" }, radio, el("span", {}, labelText));
  };

  const pop = el(
    "div",
    {
      id: "prefs-popover",
      className: "prefs-popover",
      role: "dialog",
      "aria-label": "Preferences",
    },
    el("div", { className: "prefs-popover__section-label" }, "Theme"),
    el(
      "div",
      { className: "prefs-radios", role: "radiogroup", "aria-label": "Theme mode" },
      makeThemeOption("system", "System"),
      makeThemeOption("light", "Light (Paper)"),
      makeThemeOption("dark", "Dark (Graphite)"),
    ),
    el("hr", { className: "prefs-divider" }),
    el(
      "button",
      {
        type: "button",
        className: "btn btn--sm prefs-data-btn",
        onClick: () => {
          pop.remove();
          prefsOpen = false;
          anchorBtn.setAttribute("aria-expanded", "false");
          openPrivacyDialog(health);
        },
      },
      "Your data & privacy",
    ),
    el("div", { className: "prefs-status text-muted" }, statusText),
  );

  anchorBtn.parentElement.appendChild(pop);

  const onDocClick = (evt) => {
    if (!pop.contains(evt.target) && !anchorBtn.contains(evt.target)) {
      pop.remove();
      prefsOpen = false;
      anchorBtn.setAttribute("aria-expanded", "false");
      document.removeEventListener("click", onDocClick);
      document.removeEventListener("keydown", onEsc);
    }
  };
  const onEsc = (evt) => {
    if (evt.key === "Escape") {
      pop.remove();
      prefsOpen = false;
      anchorBtn.setAttribute("aria-expanded", "false");
      anchorBtn.focus();
      document.removeEventListener("click", onDocClick);
      document.removeEventListener("keydown", onEsc);
    }
  };
  setTimeout(() => {
    document.addEventListener("click", onDocClick);
    document.addEventListener("keydown", onEsc);
  }, 0);
}

export async function refreshSidebarData() {
  try {
    const [coursesPage, health] = await Promise.all([
      api.listCourses(100, 0),
      api.getHealth().catch(() => null),
    ]);
    const activeSubjects = coursesPage.items
      .filter((c) => c.status !== "archived")
      .sort((a, b) => a.title.localeCompare(b.title));
    setState({ sidebarSubjects: activeSubjects, health });
    renderStatusBanner(health);
  } catch {
    /* keep existing state on transient failure */
  }
}

export function renderStatusBanner(health) {
  const banner = document.getElementById("global-status-banner");
  if (!banner) return;
  clearEl(banner);

  if (!health || health.status === "ok") {
    banner.hidden = true;
    return;
  }

  const issues = [];
  if (health.db !== "ok") issues.push("database");
  if (!health.llm_configured) issues.push("AI provider not configured");
  const detail = issues.length > 0 ? issues.join(", ") : "a core service";

  banner.appendChild(icon("alert", 16));
  banner.appendChild(
    el("span", {}, `System degraded: ${detail}. Some features may be unavailable.`),
  );
  banner.appendChild(
    el(
      "button",
      {
        type: "button",
        className: "btn btn--sm",
        onClick: () => refreshSidebarData().then(() => renderShell(getState().activeRoute || {})),
      },
      "Check again",
    ),
  );
  banner.hidden = false;
}

export function renderShell({ courseId = null, courseTitle = null, section = "courses", sectionLabel = "My subjects" } = {}) {
  setState({ activeRoute: { courseId, courseTitle, section, sectionLabel } });

  const shell = document.getElementById("app-shell");
  const sidebar = document.getElementById("app-sidebar");
  const topbar = document.getElementById("app-topbar");
  const backdrop = document.getElementById("shell-backdrop");
  if (!shell || !sidebar || !topbar) return;

  const collapsed = isSidebarCollapsed();
  shell.classList.toggle("is-sidebar-collapsed", collapsed);

  if (backdrop && !backdrop.dataset.bound) {
    backdrop.dataset.bound = "1";
    backdrop.addEventListener("click", closeDrawer);
  }

  const { user, sidebarSubjects = [], health = null } = getState();

  // ---- Sidebar ----
  clearEl(sidebar);

  const collapseBtn = el(
    "button",
    {
      type: "button",
      className: "icon-btn sidebar__collapse-btn",
      "aria-label": collapsed ? "Expand sidebar" : "Collapse sidebar",
      "aria-expanded": collapsed ? "false" : "true",
      title: collapsed ? "Expand sidebar" : "Collapse sidebar",
      onClick: () => {
        setSidebarCollapsed(!isSidebarCollapsed());
        renderShell(getState().activeRoute || {});
      },
    },
    icon("panel-left", 18),
  );

  const sidebarHeader = el(
    "div",
    { className: "sidebar__header" },
    el(
      "a",
      {
        href: "#/courses",
        className: "sidebar__brand",
        onClick: closeDrawer,
      },
      productMark(20),
      el("span", { className: "sidebar__wordmark" }, "IntelliLearn"),
    ),
    collapseBtn,
  );

  const mySubjectsLink = el(
    "a",
    {
      href: "#/courses",
      className: `sidebar__link${!courseId ? " is-active" : ""}`,
      "aria-current": !courseId ? "page" : null,
      title: "My subjects",
      onClick: closeDrawer,
    },
    icon("subjects", 18),
    el("span", { className: "sidebar__label" }, "My subjects"),
    el("span", { className: "sidebar__count tabular-nums" }, String(sidebarSubjects.length)),
  );

  const subjectNavItems = [];
  const visibleSubjects = sidebarSubjects.slice(0, MAX_SIDEBAR_SUBJECTS);
  for (const subj of visibleSubjects) {
    const isCurrent = courseId && subj.id === courseId;
    subjectNavItems.push(
      el(
        "a",
        {
          href: `#/courses/${subj.id}`,
          className: `sidebar__link sidebar__subject-link${isCurrent ? " is-active" : ""}`,
          "aria-current": isCurrent ? "page" : null,
          "aria-label": subj.title,
          title: subj.title,
          onClick: closeDrawer,
        },
        el("span", { className: "sidebar__monogram", "aria-hidden": "true" }, subjectMonogram(subj)),
        el("span", { className: "sidebar__label" }, subj.title),
      ),
    );
  }
  if (sidebarSubjects.length > MAX_SIDEBAR_SUBJECTS) {
    subjectNavItems.push(
      el(
        "a",
        {
          href: "#/courses",
          className: "sidebar__more-link",
          onClick: closeDrawer,
        },
        `All subjects (${sidebarSubjects.length})`,
      ),
    );
  }

  const subjectsGroup = el(
    "div",
    { className: "sidebar__group" },
    el("div", { className: "sidebar__group-label" }, "Subjects"),
    visibleSubjects.length > 0
      ? el("div", { className: "sidebar__list" }, ...subjectNavItems)
      : el("div", { className: "sidebar__empty" }, "No subjects yet"),
  );

  const prefsBtn = el(
    "button",
    {
      type: "button",
      className: "sidebar__link sidebar__prefs-btn",
      "aria-haspopup": "dialog",
      "aria-expanded": prefsOpen ? "true" : "false",
      title: "Preferences",
      onClick: (evt) => {
        evt.stopPropagation();
        renderPreferencesPopover(prefsBtn, health);
      },
    },
    icon("preferences", 18),
    el("span", { className: "sidebar__label" }, user ? user.display_name : "Preferences"),
  );

  sidebar.appendChild(sidebarHeader);
  sidebar.appendChild(el("nav", { className: "sidebar__nav", "aria-label": "Workspace" }, mySubjectsLink, subjectsGroup));
  sidebar.appendChild(el("div", { className: "sidebar__footer" }, prefsBtn));

  // ---- Topbar ----
  clearEl(topbar);
  const menuBtn = el(
    "button",
    {
      id: "topbar-menu-btn",
      type: "button",
      className: "icon-btn topbar__menu-btn",
      "aria-label": "Open workspace menu",
      "aria-expanded": drawerOpen ? "true" : "false",
      onClick: () => (drawerOpen ? closeDrawer() : openDrawer()),
    },
    icon("menu", 18),
  );

  const breadcrumbItems = [];
  if (!courseId) {
    breadcrumbItems.push(
      el("span", { className: "breadcrumb__current", "aria-current": "page" }, "My subjects"),
    );
  } else {
    breadcrumbItems.push(el("a", { href: "#/courses", className: "breadcrumb__link" }, "My subjects"));
    breadcrumbItems.push(el("span", { className: "breadcrumb__sep", "aria-hidden": "true" }, "/"));
    const subjTitle = courseTitle || "Subject";
    if (section === "overview") {
      breadcrumbItems.push(
        el(
          "span",
          { className: "breadcrumb__current breadcrumb__subject", "aria-current": "page", title: subjTitle },
          subjTitle,
        ),
      );
    } else {
      breadcrumbItems.push(
        el(
          "a",
          { href: `#/courses/${courseId}`, className: "breadcrumb__link breadcrumb__subject", title: subjTitle },
          subjTitle,
        ),
      );
      breadcrumbItems.push(el("span", { className: "breadcrumb__sep", "aria-hidden": "true" }, "/"));
      breadcrumbItems.push(
        el("span", { className: "breadcrumb__current", "aria-current": "page" }, sectionLabel),
      );
    }
  }

  const topbarRow = el(
    "div",
    { className: "topbar__row" },
    menuBtn,
    el("nav", { className: "breadcrumb", "aria-label": "Breadcrumb" }, ...breadcrumbItems),
  );
  topbar.appendChild(topbarRow);

  if (courseId) {
    const sections = [
      { id: "overview", label: "Overview", href: `#/courses/${courseId}` },
      { id: "materials", label: "Materials", href: `#/courses/${courseId}/materials` },
      { id: "study-partner", label: "Study Partner", href: `#/courses/${courseId}/study-partner` },
      { id: "quizzes", label: "Quizzes", href: `#/courses/${courseId}/quizzes` },
      { id: "analytics", label: "Analytics", href: `#/courses/${courseId}/analytics` },
      { id: "recommendations", label: "Recommendations", href: `#/courses/${courseId}/recommendations` },
      { id: "plan", label: "Study Plan", href: `#/courses/${courseId}/plan` },
    ];
    const sectionNav = el(
      "nav",
      { className: "subject-nav", "aria-label": "Subject sections" },
      ...sections.map((s) =>
        el(
          "a",
          {
            href: s.href,
            className: `subject-nav__link${section === s.id ? " is-active" : ""}`,
            "aria-current": section === s.id ? "page" : null,
          },
          s.label,
        ),
      ),
    );
    topbar.appendChild(sectionNav);
  }
}

export function announcePage(pageTitle, subjectTitle = null) {
  document.title = subjectTitle
    ? `${pageTitle} - ${subjectTitle} - IntelliLearn`
    : `${pageTitle} - IntelliLearn`;
  const live = document.getElementById("live-polite");
  if (live) {
    live.textContent = subjectTitle ? `${pageTitle}, ${subjectTitle}` : pageTitle;
  }
}
