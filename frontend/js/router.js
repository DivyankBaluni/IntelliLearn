import { api } from "./api.js";
import { renderAnalyticsPage } from "./pages/analytics.js";
import { renderCourseOverviewPage } from "./pages/course-overview.js";
import { renderCoursesPage } from "./pages/courses.js";
import { renderMaterialsPage } from "./pages/materials.js";
import { renderPlanPage } from "./pages/plan.js";
import { renderQuizzesPage } from "./pages/quizzes.js";
import { renderRecommendationsPage } from "./pages/recommendations.js";
import { renderStudyPartnerPage } from "./pages/study-partner.js";
import { clearEl, el } from "./sanitize.js";
import { announcePage, closeDrawer, refreshSidebarData, renderShell } from "./shell.js";
import { setState } from "./state.js";

async function loadCurrentUser() {
  try {
    const user = await api.getMe();
    setState({ user });
  } catch {
    setState({ user: null });
  }
}

function renderNotFound(root, message = "Page not found.") {
  renderShell({ courseId: null, section: "not-found", sectionLabel: "Not found" });
  announcePage("Not found");
  clearEl(root);
  root.appendChild(
    el(
      "div",
      { className: "empty-state" },
      el("h1", { className: "page-title" }, "Not found"),
      el("p", {}, message),
      el("a", { href: "#/courses", className: "btn btn--primary btn--sm" }, "Go to My subjects"),
    ),
  );
}

async function route() {
  const root = document.getElementById("app-root");
  if (!root) return;
  closeDrawer();

  const hash = window.location.hash || "#/courses";
  const rawPath = hash.startsWith("#") ? hash.slice(1) : hash;
  const path = rawPath.split("?")[0] || "/courses";

  const spConvMatch = /^\/courses\/([0-9a-f-]+)\/study-partner\/([0-9a-f-]+)$/i.exec(path);
  if (spConvMatch) {
    await renderStudyPartnerPage(root, spConvMatch[1], spConvMatch[2]);
    return;
  }

  const spMatch = /^\/courses\/([0-9a-f-]+)\/study-partner$/i.exec(path);
  if (spMatch) {
    await renderStudyPartnerPage(root, spMatch[1], null);
    return;
  }

  const matMatch = /^\/courses\/([0-9a-f-]+)\/materials$/i.exec(path);
  if (matMatch) {
    await renderMaterialsPage(root, matMatch[1]);
    return;
  }

  const qzMatch = /^\/courses\/([0-9a-f-]+)\/quizzes$/i.exec(path);
  if (qzMatch) {
    await renderQuizzesPage(root, qzMatch[1]);
    return;
  }

  const anMatch = /^\/courses\/([0-9a-f-]+)\/analytics$/i.exec(path);
  if (anMatch) {
    await renderAnalyticsPage(root, anMatch[1]);
    return;
  }

  const recMatch = /^\/courses\/([0-9a-f-]+)\/recommendations$/i.exec(path);
  if (recMatch) {
    await renderRecommendationsPage(root, recMatch[1]);
    return;
  }

  const planMatch = /^\/courses\/([0-9a-f-]+)\/plan$/i.exec(path);
  if (planMatch) {
    await renderPlanPage(root, planMatch[1]);
    return;
  }

  const courseMatch = /^\/courses\/([0-9a-f-]+)$/i.exec(path);
  if (courseMatch) {
    await renderCourseOverviewPage(root, courseMatch[1]);
    return;
  }

  if (path === "/" || path === "/courses") {
    await renderCoursesPage(root);
    return;
  }

  renderNotFound(root);
}

window.addEventListener("hashchange", route);
window.addEventListener("DOMContentLoaded", async () => {
  await Promise.all([loadCurrentUser(), refreshSidebarData()]);
  await route();
});
