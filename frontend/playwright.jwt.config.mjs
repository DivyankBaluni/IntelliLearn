import { defineConfig } from "@playwright/test";

const PORT = process.env.PLAYWRIGHT_JWT_PORT || "8003";

export default defineConfig({
  testDir: "./tests/e2e",
  testMatch: "**/08_two_account_isolation.spec.mjs",
  timeout: 120000,
  expect: { timeout: 15000 },
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    viewport: { width: 1280, height: 800 },
    trace: "off",
  },
  webServer: {
    command: `..\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port ${PORT}`,
    cwd: "../backend",
    url: `http://127.0.0.1:${PORT}/api/v1/health`,
    reuseExistingServer: false,
    timeout: 60000,
    env: {
      ...process.env,
      ENVIRONMENT: "test",
      AUTH_MODE: "jwt",
      ALLOW_REGISTRATION: "true",
      EMAIL_VERIFICATION_REQUIRED: "false",
      LLM_PROVIDER: "fake",
      API_PORT: PORT,
    },
  },
});
