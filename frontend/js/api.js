import { API_BASE_URL } from "./config.js";
import { clearSessionState, getState, setSessionHint, setState } from "./state.js";

const ERROR_MESSAGES = {
  invalid_credentials: "Invalid email or password.",
  email_not_verified: "Please verify your email address before signing in.",
  email_exists: "An account with this email already exists.",
  weak_password: "Choose a stronger passphrase (at least 12 characters, not common).",
  invalid_auth_token: "This verification or reset token is invalid or has expired.",
  registration_disabled: "New account registration is currently disabled.",
  duplicate_course: "A course with this title already exists.",
  duplicate_topic: "A sibling topic with this title already exists.",
  topic_cycle: "Moving a topic under its own descendant is not allowed.",
  prerequisite_cycle: "That prerequisite would create a dependency cycle.",
  cross_course_prerequisite: "Prerequisites must belong to the same course.",
  default_topic_protected: "The default General topic cannot be deleted.",
  topic_not_empty: "Topic has child topics or materials. Use cascade delete to remove all.",
  duplicate_material: "This file has already been uploaded to this course.",
  file_too_large: "The selected file exceeds the maximum upload size.",
  invalid_file_type: "Only valid PDF files are accepted.",
  pdf_encrypted: "Encrypted or password-protected PDFs are not supported.",
  pdf_corrupt: "The uploaded PDF appears corrupt or unreadable.",
  pdf_too_many_pages: "The PDF exceeds the maximum allowed page count.",
  no_extractable_text: "No readable text found in this PDF (scanned PDF?).",
  extraction_timeout: "PDF text extraction timed out.",
  embedding_unavailable: "Embedding model is currently unavailable.",
  index_write_failed: "Failed to update course vector index.",
  material_busy: "This material is currently processing and cannot be modified.",
  no_ready_material: "Upload and wait for at least one PDF material to finish processing.",
  material_not_ready: "One or more selected materials are not ready yet.",
  llm_not_configured: "LLM provider is not configured. Check server settings.",
  llm_unavailable: "LLM provider is temporarily unavailable. Please try again.",
  llm_invalid_output: "The AI response could not be validated. Please try again.",
  index_unavailable: "Course vector index is unavailable. Try reprocessing or reindexing.",
  rate_limited: "Too many requests. Please wait a moment and try again.",
  origin_not_allowed: "Request blocked by origin security policy.",
};

export class ApiError extends Error {
  constructor(status, code, message, details = null, requestId = null) {
    super(ERROR_MESSAGES[code] || message || "Request failed.");
    this.name = "ApiError";
    this.status = status;
    this.code = code || "unknown_error";
    this.details = details;
    this.requestId = requestId;
  }
}

const STATE_CHANGING = new Set(["POST", "PUT", "PATCH", "DELETE"]);
let _refreshPromise = null;

async function tryRefreshSession() {
  if (_refreshPromise) return _refreshPromise;
  _refreshPromise = (async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers: { "X-IntelliLearn-Client": "web" },
      });
      if (!res.ok) {
        clearSessionState();
        return false;
      }
      const data = await res.json();
      setSessionHint(true);
      setState({
        accessToken: data.access_token,
        user: data.user,
        lastSignedInUserId: data.user?.id || null,
        signedOutInTab: false,
      });
      return true;
    } catch {
      clearSessionState();
      return false;
    } finally {
      _refreshPromise = null;
    }
  })();
  return _refreshPromise;
}

async function request(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});
  if (STATE_CHANGING.has(method)) {
    headers.set("X-IntelliLearn-Client", "web");
  }
  if (options.json !== undefined) {
    headers.set("Content-Type", "application/json");
  }
  const { accessToken, authMode } = getState();
  if (accessToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }

  const credentials =
    options.credentials ||
    (path === "/auth/mode"
      ? "same-origin"
      : authMode === "jwt" || path.startsWith("/auth/")
        ? "include"
        : "same-origin");

  let res;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      credentials,
      signal: options.signal,
      body: options.json !== undefined ? JSON.stringify(options.json) : options.body,
    });
  } catch {
    throw new ApiError(
      0,
      "network_error",
      `Cannot reach the IntelliLearn API server (${API_BASE_URL}). Make sure the backend server is running.`,
    );
  }

  if (res.status === 401 && !options._retried && !path.startsWith("/auth/")) {
    const refreshed = await tryRefreshSession();
    if (refreshed) {
      return request(path, { ...options, _retried: true });
    }
    if (authMode === "jwt" && typeof window !== "undefined") {
      window.location.replace("#/login");
    }
  }

  if (res.status === 204) {
    return null;
  }

  const contentType = res.headers.get("content-type") || "";
  const isJson = contentType.includes("application/json");
  const payload = isJson ? await res.json() : null;

  if (!res.ok) {
    const err = payload?.error;
    throw new ApiError(
      res.status,
      err?.code || `http_${res.status}`,
      err?.message || res.statusText,
      err?.details ?? null,
      err?.request_id || res.headers.get("X-Request-ID"),
    );
  }
  return payload;
}

export const api = {
  getAvailability: () => request("/availability"),
  updatePlannerPreferences: (data) =>
    request("/availability/preferences", { method: "PUT", json: data }),
  replaceWeeklyRules: (rules) =>
    request("/availability/weekly", { method: "PUT", json: { rules } }),
  addAvailabilityException: (data) =>
    request("/availability/exceptions", { method: "POST", json: data }),
  deleteAvailabilityException: (exceptionId) =>
    request(`/availability/exceptions/${exceptionId}`, { method: "DELETE" }),
  listGlobalSessions: (params = {}) => {
    const qs = new URLSearchParams();
    if (params.start_date) qs.set("start_date", params.start_date);
    if (params.end_date) qs.set("end_date", params.end_date);
    if (params.course_id) qs.set("course_id", params.course_id);
    if (params.status) qs.set("status", params.status);
    const q = qs.toString();
    return request(`/global-planner/sessions${q ? `?${q}` : ""}`);
  },
  generateGlobalTimetable: (data) =>
    request("/global-planner/generate", { method: "POST", json: data }),
  adjustGlobalTimetable: (data) =>
    request("/global-planner/adjust", { method: "POST", json: data }),
  createGlobalSession: (data) =>
    request("/global-planner/sessions", { method: "POST", json: data }),
  updateGlobalSession: (sessionId, data) =>
    request(`/global-planner/sessions/${sessionId}`, { method: "PATCH", json: data }),
  deleteGlobalSession: (sessionId) =>
    request(`/global-planner/sessions/${sessionId}`, { method: "DELETE" }),

  getHealth: () => request("/health"),
  getAuthMode: () =>
    request("/auth/mode", {
      signal:
        typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function"
          ? AbortSignal.timeout(8000)
          : undefined,
    }),
  getDevOutbox: (email = "") =>
    request(`/auth/dev-outbox${email ? `?email=${encodeURIComponent(email)}` : ""}`),
  register: (data) => request("/auth/register", { method: "POST", json: data }),
  verifyEmail: (token) => request("/auth/verify-email", { method: "POST", json: { token } }),
  resendVerification: (email) =>
    request("/auth/resend-verification", { method: "POST", json: { email } }),
  login: (data) => request("/auth/login", { method: "POST", json: data }),
  refreshSession: tryRefreshSession,
  logout: () => request("/auth/logout", { method: "POST" }),
  forgotPassword: (email) =>
    request("/auth/forgot-password", { method: "POST", json: { email } }),
  resetPassword: (token, newPassword) =>
    request("/auth/reset-password", {
      method: "POST",
      json: { token, new_password: newPassword },
    }),
  getMe: () => request("/users/me"),
  updateMe: (data) => request("/users/me", { method: "PATCH", json: data }),

  listCourses: (limit = 50, offset = 0) =>
    request(`/courses?limit=${limit}&offset=${offset}`),
  createCourse: (data) => request("/courses", { method: "POST", json: data }),
  getCourse: (courseId) => request(`/courses/${courseId}`),
  updateCourse: (courseId, data) => request(`/courses/${courseId}`, { method: "PATCH", json: data }),
  deleteCourse: (courseId) => request(`/courses/${courseId}`, { method: "DELETE" }),
  getCourseProgress: (courseId) => request(`/courses/${courseId}/progress`),

  listTopics: (courseId, tree = false) =>
    request(`/courses/${courseId}/topics?tree=${tree ? "true" : "false"}`),
  createTopic: (courseId, data) =>
    request(`/courses/${courseId}/topics`, { method: "POST", json: data }),
  updateTopic: (topicId, data) => request(`/topics/${topicId}`, { method: "PATCH", json: data }),
  deleteTopic: (topicId, cascade = false) =>
    request(`/topics/${topicId}?cascade=${cascade ? "true" : "false"}`, { method: "DELETE" }),
  setTopicPrerequisites: (topicId, prerequisiteIds) =>
    request(`/topics/${topicId}/prerequisites`, {
      method: "PUT",
      json: { prerequisite_topic_ids: prerequisiteIds },
    }),
  mergeTopics: (targetTopicId, sourceTopicId) =>
    request(`/topics/${targetTopicId}/merge`, {
      method: "POST",
      json: { source_topic_id: sourceTopicId },
    }),
  refreshExamEvidence: (courseId) =>
    request(`/courses/${courseId}/topics/exam-evidence`, { method: "POST" }),

  listMaterials: (courseId, limit = 50, offset = 0) =>
    request(`/courses/${courseId}/materials?limit=${limit}&offset=${offset}`),
  getMaterial: (materialId) => request(`/materials/${materialId}`),
  uploadMaterial: (courseId, formData) =>
    request(`/courses/${courseId}/materials`, { method: "POST", body: formData }),
  updateMaterial: (materialId, data) =>
    request(`/materials/${materialId}`, { method: "PATCH", json: data }),
  deleteMaterial: (materialId) => request(`/materials/${materialId}`, { method: "DELETE" }),
  reprocessMaterial: (materialId) =>
    request(`/materials/${materialId}/reprocess`, { method: "POST" }),
  listMaterialChunks: (materialId, limit = 50, offset = 0) =>
    request(`/materials/${materialId}/chunks?limit=${limit}&offset=${offset}`),
  materialFileUrl: (materialId) => `${API_BASE_URL}/materials/${materialId}/file`,
  downloadMaterialFile: async (materialId, fallbackFilename = "material.pdf", retried = false) => {
    const headers = new Headers();
    const { accessToken, authMode } = getState();
    if (accessToken) {
      headers.set("Authorization", `Bearer ${accessToken}`);
    }
    const res = await fetch(`${API_BASE_URL}/materials/${materialId}/file`, {
      method: "GET",
      headers,
      credentials: authMode === "jwt" ? "include" : "same-origin",
    });
    if (res.status === 401 && !retried) {
      const refreshed = await tryRefreshSession();
      if (refreshed) {
        return api.downloadMaterialFile(materialId, fallbackFilename, true);
      }
    }
    if (!res.ok) {
      throw new ApiError(res.status, `http_${res.status}`, "Unable to download material file.");
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    try {
      const a = document.createElement("a");
      a.href = url;
      a.download = fallbackFilename;
      document.body.appendChild(a);
      a.click();
      a.remove();
    } finally {
      URL.revokeObjectURL(url);
    }
  },

  listConversations: (courseId, limit = 50, offset = 0) =>
    request(`/courses/${courseId}/conversations?limit=${limit}&offset=${offset}`),
  createConversation: (courseId, data = {}) =>
    request(`/courses/${courseId}/conversations`, { method: "POST", json: data }),
  getConversation: (conversationId, limit = 100, offset = 0) =>
    request(`/conversations/${conversationId}?limit=${limit}&offset=${offset}`),
  updateConversation: (conversationId, data) =>
    request(`/conversations/${conversationId}`, { method: "PATCH", json: data }),
  deleteConversation: (conversationId) =>
    request(`/conversations/${conversationId}`, { method: "DELETE" }),
  postMessage: (conversationId, data) =>
    request(`/conversations/${conversationId}/messages`, { method: "POST", json: data }),

  listQuizzes: (courseId, limit = 50, offset = 0) =>
    request(`/courses/${courseId}/quizzes?limit=${limit}&offset=${offset}`),
  createQuiz: (courseId, data) =>
    request(`/courses/${courseId}/quizzes`, { method: "POST", json: data }),
  getQuiz: (quizId) => request(`/quizzes/${quizId}`),
  deleteQuiz: (quizId) => request(`/quizzes/${quizId}`, { method: "DELETE" }),
  startAttempt: (quizId) => request(`/quizzes/${quizId}/attempts`, { method: "POST" }),
  listAttempts: (quizId, limit = 50, offset = 0) =>
    request(`/quizzes/${quizId}/attempts?limit=${limit}&offset=${offset}`),
  getAttempt: (attemptId) => request(`/attempts/${attemptId}`),
  submitAttempt: (attemptId, data) =>
    request(`/attempts/${attemptId}/submit`, { method: "POST", json: data }),

  getAnalyticsOverview: (courseId) => request(`/courses/${courseId}/analytics/overview`),
  getAnalyticsTopics: (courseId) => request(`/courses/${courseId}/analytics/topics`),
  getAnalyticsHistory: (courseId, topicId = null) =>
    request(`/courses/${courseId}/analytics/history${topicId ? `?topic_id=${topicId}` : ""}`),
  getAnalyticsActivity: (courseId) => request(`/courses/${courseId}/analytics/activity`),
  recomputeAnalytics: (courseId) =>
    request(`/courses/${courseId}/analytics/recompute`, { method: "POST" }),

  listRecommendations: (courseId, status = "active") =>
    request(`/courses/${courseId}/recommendations?status=${encodeURIComponent(status)}`),
  refreshRecommendations: (courseId) =>
    request(`/courses/${courseId}/recommendations/refresh`, { method: "POST" }),
  updateRecommendation: (recId, data) =>
    request(`/recommendations/${recId}`, { method: "PATCH", json: data }),

  listStudyPlans: (courseId, limit = 20, offset = 0) =>
    request(`/courses/${courseId}/study-plans?limit=${limit}&offset=${offset}`),
  createStudyPlan: (courseId, data) =>
    request(`/courses/${courseId}/study-plans`, { method: "POST", json: data }),
  getStudyPlan: (planId) => request(`/study-plans/${planId}`),
  updateStudyPlan: (planId, data) =>
    request(`/study-plans/${planId}`, { method: "PATCH", json: data }),
  deleteStudyPlan: (planId) => request(`/study-plans/${planId}`, { method: "DELETE" }),
  adjustStudyPlan: (planId, today) =>
    request(`/study-plans/${planId}/adjust`, { method: "POST", json: { today } }),
  addStudyTask: (planId, data) =>
    request(`/study-plans/${planId}/tasks`, { method: "POST", json: data }),
  updateStudyTask: (taskId, data) =>
    request(`/study-tasks/${taskId}`, { method: "PATCH", json: data }),
  deleteStudyTask: (taskId) => request(`/study-tasks/${taskId}`, { method: "DELETE" }),

  getActiveMlModel: () => request("/ml/models/active"),

  getLlmKeyStatus: () => request("/users/me/llm-key"),
  saveLlmKey: (apiKey) =>
    request("/users/me/llm-key", { method: "PUT", json: { api_key: apiKey } }),
  testLlmKey: (apiKey = null) =>
    request("/users/me/llm-key/test", {
      method: "POST",
      json: apiKey ? { api_key: apiKey } : {},
    }),
  deleteLlmKey: () => request("/users/me/llm-key", { method: "DELETE" }),
};
