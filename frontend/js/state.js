const state = {
  authMode: "jwt",
  allowRegistration: true,
  emailVerificationRequired: true,
  emailDeliveryMode: "smtp",
  backendReachable: true,
  backendError: null,
  accessToken: null,
  user: null,
  courses: [],
  currentCourse: null,
  sidebarSubjects: [],
  activeRoute: null,
  health: null,
  postLoginRedirect: null,
  lastSignedInUserId: null,
  signedOutInTab: false,
};

const listeners = new Set();

export function getState() {
  return state;
}

export function setState(patch) {
  Object.assign(state, patch);
  for (const fn of listeners) {
    fn(state);
  }
}

const SESSION_HINT_KEY = "intellilearn.has_session";

export function hasSessionHint() {
  try {
    return typeof localStorage !== "undefined" && localStorage.getItem(SESSION_HINT_KEY) === "1";
  } catch {
    return false;
  }
}

export function setSessionHint(active) {
  try {
    if (typeof localStorage === "undefined") return;
    if (active) {
      localStorage.setItem(SESSION_HINT_KEY, "1");
    } else {
      localStorage.removeItem(SESSION_HINT_KEY);
    }
  } catch {
    /* ignore */
  }
}

export function setPostLoginRedirect(rawPath) {
  if (!rawPath) {
    state.postLoginRedirect = null;
    return;
  }
  if (
    typeof rawPath === "string" &&
    rawPath.startsWith("/") &&
    rawPath !== "/" &&
    !/^\/(login|register|verify-email|forgot-password|reset-password)(\?|$)/i.test(rawPath)
  ) {
    state.postLoginRedirect = rawPath;
  }
}

export function consumePostLoginRedirect() {
  const target = state.postLoginRedirect;
  state.postLoginRedirect = null;
  return target;
}

export function clearSessionState() {
  setSessionHint(false);
  try {
    if (typeof sessionStorage !== "undefined") {
      sessionStorage.removeItem("intellilearn.sp_handoff");
    }
  } catch {
    /* ignore */
  }
  setState({
    accessToken: null,
    user: null,
    courses: [],
    currentCourse: null,
    sidebarSubjects: [],
    activeRoute: null,
    postLoginRedirect: null,
  });
}

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
