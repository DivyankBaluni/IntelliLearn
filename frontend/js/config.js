export const API_BASE_URL = "/api/v1";

/**
 * Return an explicit error notice when the frontend is opened from an
 * unsupported static preview origin (`file://` or Live Server port `5500`).
 * Never fall back to legacy single-user port `8000`.
 */
export function getUnsupportedOriginReason() {
  if (typeof window === "undefined") return null;
  if (window.location.protocol === "file:") {
    return "Opening index.html directly via file:// is not supported. Launch IntelliLearn from its authenticated FastAPI server (for example http://127.0.0.1:8010/#/login).";
  }
  if (window.location.port === "5500") {
    return "Static Live Server preview (port 5500) is not a supported runtime origin because JWT sessions, security headers, and backend routing require the FastAPI origin. Open IntelliLearn at your running FastAPI URL (for local UAT: http://127.0.0.1:8010/#/login).";
  }
  return null;
}
