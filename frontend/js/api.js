import { API_BASE_URL } from "./config.js";

const ERROR_MESSAGES = {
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

async function request(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});
  if (STATE_CHANGING.has(method)) {
    headers.set("X-IntelliLearn-Client", "web");
  }
  if (options.json !== undefined) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    body: options.json !== undefined ? JSON.stringify(options.json) : options.body,
  });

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
  getHealth: () => request("/health"),
  getMe: () => request("/users/me"),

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
};
