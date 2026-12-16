import { api } from "./api.js";
import { getUnsupportedOriginReason } from "./config.js";
import { renderAnalyticsPage } from "./pages/analytics.js";
import {
  renderForgotPasswordPage,
  renderLoginPage,
  renderRegisterPage,
  renderResetPasswordPage,
  renderUnsupportedOriginPage,
  renderVerifyEmailPage,
} from "./pages/auth.js";
import { renderCourseOverviewPage } from "./pages/course-overview.js";
import { renderCoursesPage } from "./pages/courses.js";
import { renderMaterialsPage } from "./pages/materials.js";
import { renderPlanPage } from "./pages/plan.js";
import { renderQuizzesPage } from "./pages/quizzes.js";
import { renderRecommendationsPage } from "./pages/recommendations.js";
import { renderStudyPartnerPage } from "./pages/study-partner.js";
import { renderGlobalTimetablePage } from "./pages/timetable.js";
import { clearEl, el } from "./sanitize.js";
import { announcePage, closeDrawer, refreshSidebarData, renderShell } from "./shell.js";
import { clearToasts } from "./ui/toast.js";
import { clearSessionState, consumePostLoginRedirect, getState, hasSessionHint, setPostLoginRedirect, setState } from "./state.js";

const PUBLIC_AUTH_ROUTES = new Set([
  "/login",
  "/register",
  "/verify-email",
  "/forgot-password",
  "/reset-password",
]);

let initialBootComplete = false;
let _preservePostLoginOnNextLoginRoute = false;
let _isPopstateNav = false;

async function loadInitialSession() {
  const unsupportedOriginMsg = getUnsupportedOriginReason();
  if (unsupportedOriginMsg) {
    clearSessionState();
    setState({
      authMode: "jwt",
      user: null,
      accessToken: null,
      backendReachable: false,
      backendError: unsupportedOriginMsg,
    });
    return;
  }
  try {
    const modeInfo = await api.getAuthMode();
    setState({
      authMode: modeInfo.auth_mode,
      allowRegistration: modeInfo.allow_registration,
      emailVerificationRequired: modeInfo.email_verification_required,
      emailDeliveryMode: modeInfo.email_delivery_mode || "smtp",
      backendReachable: true,
      backendError: null,
    });
    if (modeInfo.auth_mode === "jwt") {
      if (hasSessionHint()) {
        await api.refreshSession();
      }
      return;
    }
  } catch (err) {
    // Fail closed to JWT login screen when the backend API is unreachable.
    setState({
      authMode: "jwt",
      user: null,
      accessToken: null,
      backendReachable: false,
      backendError: err?.message || "Cannot reach the IntelliLearn backend server.",
    });
    return;
  }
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
  clearToasts();

  const unsupportedOriginMsg = getUnsupportedOriginReason();
  if (unsupportedOriginMsg) {
    clearEl(root);
    renderUnsupportedOriginPage(root, unsupportedOriginMsg);
    return;
  }

  const hash = window.location.hash || "";
  const rawPath = hash.startsWith("#") ? hash.slice(1) : hash;
  const path = rawPath.split("?")[0] || "/";

  const { authMode, user } = getState();
  if (authMode !== "jwt" && PUBLIC_AUTH_ROUTES.has(path)) {
    window.location.hash = "#/courses";
    return;
  }
  if (authMode === "jwt" && user && (path === "/login" || path === "/register")) {
    window.location.hash = "#/courses";
    return;
  }
  if (path === "/login") {
    if (_preservePostLoginOnNextLoginRoute) {
      _preservePostLoginOnNextLoginRoute = false;
    } else {
      setPostLoginRedirect(null);
    }
    renderLoginPage(root);
    return;
  }
  if (path === "/register") {
    renderRegisterPage(root);
    return;
  }
  if (path === "/verify-email") {
    renderVerifyEmailPage(root);
    return;
  }
  if (path === "/forgot-password") {
    renderForgotPasswordPage(root);
    return;
  }
  if (path === "/reset-password") {
    renderResetPasswordPage(root);
    return;
  }

  if (authMode === "jwt" && !user && !PUBLIC_AUTH_ROUTES.has(path)) {
    const skipCaptureAfterLogout = getState().signedOutInTab && _isPopstateNav;
    if (path !== "/" && path !== "" && !skipCaptureAfterLogout) {
      setPostLoginRedirect(rawPath);
      _preservePostLoginOnNextLoginRoute = true;
    } else {
      setPostLoginRedirect(null);
    }
    clearEl(root);
    window.location.replace("#/login");
    renderLoginPage(root);
    return;
  }
  const shell = document.getElementById("app-shell");
  if (shell) shell.classList.remove("is-auth-screen");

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

  if (path === "/timetable") {
    await renderGlobalTimetablePage(root);
    return;
  }

  if (path === "/" || path === "/courses") {
    await renderCoursesPage(root);
    return;
  }

  renderNotFound(root);
}

window.addEventListener("popstate", () => {
  _isPopstateNav = true;
  setTimeout(() => {
    _isPopstateNav = false;
  }, 0);
});
window.addEventListener("hashchange", () => {
  if (!initialBootComplete) return;
  route();
});
window.addEventListener("pageshow", (evt) => {
  if (evt.persisted && getState().authMode === "jwt" && !getState().user) {
    const root = document.getElementById("app-root");
    if (root) {
      clearEl(root);
      renderLoginPage(root);
    }
  }
});
window.addEventListener("DOMContentLoaded", async () => {
  await loadInitialSession();
  initialBootComplete = true;
  if (getState().user) {
    await refreshSidebarData();
  }
  await route();
});
