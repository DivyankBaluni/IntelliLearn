import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import {
  SAMPLE_PDF,
  attachErrorCollectors,
  createCourseAndDeleteLater,
  deleteCourseByTitle,
} from "./helpers.mjs";

async function expectNoSeriousAxeViolations(page, label) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  const severe = results.violations.filter(
    (v) => v.impact === "critical" || v.impact === "serious",
  );
  expect(
    severe,
    `Axe critical/serious violations on ${label}: ${JSON.stringify(
      severe.map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.length })),
    )}`,
  ).toEqual([]);
}

test("Automated axe-core audit, reduced-motion, and modal Tab focus trap across Paper Light & Graphite Dark", async ({ page }) => {
  const { consoleErrors, failedRequests } = attachErrorCollectors(page);
  const title = "E2E Axe Course";

  await page.emulateMedia({ reducedMotion: "reduce" });
  await createCourseAndDeleteLater(page, title, "CSC305");

  try {
    await page.locator(".course-card", { hasText: title }).getByRole("link", { name: "Overview" }).click();
    await page.getByRole("button", { name: "Add topic" }).click();
    await page.locator("#topic-title").fill("Deadlocks");
    await page.getByRole("button", { name: "Add topic" }).last().click();
    await expect(page.locator(".topic-row", { hasText: "Deadlocks" })).toBeVisible();

    // Verify modal Tab focus trap
    await page.getByRole("button", { name: "Add topic" }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    for (let i = 0; i < 6; i += 1) {
      await page.keyboard.press("Tab");
      const insideModal = await page.evaluate(() =>
        Boolean(document.activeElement?.closest(".modal")),
      );
      expect(insideModal).toBe(true);
    }
    await page.keyboard.press("Escape");

    // Upload PDF for populated views
    await page.locator(".subject-nav").getByRole("link", { name: "Materials" }).click();
    await page.locator("#mat-file").setInputFiles(SAMPLE_PDF);
    await page.locator("#mat-topic").selectOption({ label: "Deadlocks" });
    await page.getByRole("button", { name: "Upload PDF" }).click();
    await expect(page.locator(".material-row .badge--success")).toContainText("ready", { timeout: 45000 });

    for (const theme of ["light", "dark"]) {
      await page.locator(".sidebar__prefs-btn").click();
      await page.locator(`input[name='il-theme'][value='${theme}']`).check();
      await page.keyboard.press("Escape");

      await page.goto("/#/courses");
      await expect(page.getByRole("heading", { name: "My subjects" })).toBeVisible();
      await expectNoSeriousAxeViolations(page, `dashboard-${theme}`);

      await page.locator(".course-card", { hasText: title }).getByRole("link", { name: "Overview" }).click();
      await expect(page.getByRole("heading", { name: title })).toBeVisible();
      await expectNoSeriousAxeViolations(page, `overview-${theme}`);

      await page.locator(".subject-nav").getByRole("link", { name: "Study Partner" }).click();
      await expect(page.locator("#sp-question")).toBeVisible();
      await expectNoSeriousAxeViolations(page, `study-partner-${theme}`);

      await page.locator(".subject-nav").getByRole("link", { name: "Quizzes" }).click();
      await expect(page.locator("#qz-topic")).toBeVisible();
      await expectNoSeriousAxeViolations(page, `quizzes-${theme}`);

      await page.locator(".subject-nav").getByRole("link", { name: "Study Plan" }).click();
      await expect(page.getByRole("heading", { name: "Study Plan" })).toBeVisible();
      await expectNoSeriousAxeViolations(page, `plan-${theme}`);

      await page.locator(".subject-nav").getByRole("link", { name: "Recommendations" }).click();
      await expect(page.getByRole("heading", { name: "What to Study Next" })).toBeVisible();
      await expectNoSeriousAxeViolations(page, `recommendations-${theme}`);

      await page.locator(".subject-nav").getByRole("link", { name: "Analytics" }).click();
      await expect(page.getByRole("heading", { name: "Analytics" })).toBeVisible();
      await expectNoSeriousAxeViolations(page, `analytics-${theme}`);
    }

    expect(consoleErrors).toEqual([]);
    expect(failedRequests).toEqual([]);
  } finally {
    await deleteCourseByTitle(page, title);
  }
});
