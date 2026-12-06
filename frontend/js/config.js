export const API_BASE_URL =
  typeof window !== "undefined" && window.location.port === "5500"
    ? `http://${window.location.hostname}:8000/api/v1`
    : "/api/v1";
