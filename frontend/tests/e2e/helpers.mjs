import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
export const REPO_ROOT = path.resolve(__dirname, "../../..");
export const SAMPLE_PDF = path.join(REPO_ROOT, "data", "tmp", "sample_os.pdf");
export const SCREENSHOT_DIR =
  process.env.PLAYWRIGHT_SCREENSHOT_DIR ||
  path.join(REPO_ROOT, "data", "tmp", "playwright-screenshots");

export function attachErrorCollectors(page) {
  const consoleErrors = [];
  const failedRequests = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("pageerror", (err) => consoleErrors.push(err.message));
  page.on("response", (res) => {
    if (res.status() >= 400) failedRequests.push(`${res.status()} ${res.url()}`);
  });
  return { consoleErrors, failedRequests };
}

export async function createCourseAndDeleteLater(page, title, code = "CSC301") {
  await deleteCourseByTitle(page, title);
  await page.goto("/#/courses");
  await page.getByRole("button", { name: "Add subject" }).click();
  await page.locator("#course-title").fill(title);
  await page.locator("#course-code").fill(code);
  await page.getByRole("button", { name: "Add subject" }).last().click();
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
}

export async function deleteCourseByTitle(page, title) {
  await page.goto("/#/courses");
  await expect(page.locator(".stats-row, .empty-state").first()).toBeVisible();
  const card = page.locator(".course-card", { hasText: title });
  if ((await card.count()) === 0) return;
  await card.getByRole("button", { name: "Edit" }).click();
  await page.getByRole("button", { name: "Delete" }).click();
  await page.getByRole("button", { name: "Delete subject" }).click();
  await expect(page.locator(".course-card", { hasText: title })).toHaveCount(0);
}
