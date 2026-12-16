import { expect, test } from "@playwright/test";
import {
  SAMPLE_PDF,
  attachErrorCollectors,
  createCourseAndDeleteLater,
  deleteCourseByTitle,
} from "./helpers.mjs";

test("Quiz generation, answer hiding, source evidence, and Explain in Study Partner handoff", async ({ page }) => {
  const { consoleErrors, failedRequests } = attachErrorCollectors(page);
  const title = "E2E Quiz Course";

  await createCourseAndDeleteLater(page, title, "CSC303");
  try {
    await page.getByRole("link", { name: "Overview" }).first().click();
    await page.getByRole("button", { name: "Add topic" }).click();
    await page.locator("#topic-title").fill("Deadlocks");
    await page.getByRole("button", { name: "Add topic" }).last().click();

    await page.getByRole("button", { name: "Add topic" }).click();
    await page.locator("#topic-title").fill("Empty Topic");
    await page.getByRole("button", { name: "Add topic" }).last().click();
    await expect(page.getByText("Empty Topic")).toBeVisible();

    await page.locator(".subject-nav").getByRole("link", { name: "Materials" }).click();
    await page.locator("#mat-file").setInputFiles(SAMPLE_PDF);
    await page.locator("#mat-topic").selectOption({ label: "Deadlocks" });
    await page.getByRole("button", { name: "Upload PDF" }).click();
    await expect(page.locator(".material-row .badge--success")).toContainText("ready", { timeout: 25000 });

    await page.locator(".subject-nav").getByRole("link", { name: "Quizzes" }).click();
    await expect(page.locator("#qz-general-knowledge")).not.toBeChecked();
    await expect(page.locator("#qz-topic option", { hasText: "Empty Topic (no ready materials)" })).toBeDisabled();
    await page.locator("#qz-topic").selectOption({ label: "Deadlocks" });
    await page.locator("#qz-count").fill("3");
    await page.getByRole("button", { name: "Generate quiz" }).click();
    await expect(page.getByRole("button", { name: "Take quiz" }).first()).toBeVisible({ timeout: 20000 });

    const quizGetPromise = page.waitForResponse(
      (r) => /\/api\/v1\/quizzes\/[0-9a-f-]+$/.test(r.url()) && r.request().method() === "GET",
    );
    await page.getByRole("button", { name: "Take quiz" }).first().click();
    const quizJson = await (await quizGetPromise).json();
    for (const q of quizJson.questions) {
      expect(q.correct_index).toBeUndefined();
    }

    const fieldsets = page.locator("fieldset.quiz-question-card");
    const cardBox = await fieldsets.nth(0).boundingBox();
    const legendBox = await fieldsets.nth(0).locator("legend.quiz-question-legend").boundingBox();
    expect(cardBox).not.toBeNull();
    expect(legendBox).not.toBeNull();
    expect(legendBox.y).toBeGreaterThanOrEqual(cardBox.y + 8);
    expect(legendBox.x + legendBox.width).toBeLessThanOrEqual(cardBox.x + cardBox.width + 1);
    await fieldsets.nth(0).locator("input[type='radio']").nth(0).check();
    await fieldsets.nth(1).locator("input[type='radio']").nth(1).check();
    await page.getByRole("button", { name: "Submit quiz" }).click();

    await expect(page.getByRole("heading", { name: "Quiz Results" })).toBeVisible();
    await expect(page.locator(".quiz-sources-box").first()).toBeVisible();

    await page.getByRole("button", { name: "Explain in Study Partner" }).first().click();
    await expect(page).toHaveURL(/study-partner/);
    expect(await page.locator("#sp-question").inputValue()).toContain("Question:");
    expect(await page.locator("#sp-mode").inputValue()).toBe("explain");

    expect(consoleErrors).toEqual([]);
    expect(failedRequests).toEqual([]);
  } finally {
    await deleteCourseByTitle(page, title);
  }
});
