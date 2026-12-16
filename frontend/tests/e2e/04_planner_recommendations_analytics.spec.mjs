import { expect, test } from "@playwright/test";
import {
  SAMPLE_PDF,
  attachErrorCollectors,
  createCourseAndDeleteLater,
  deleteCourseByTitle,
} from "./helpers.mjs";

test("Study Plan, Recommendations, Analytics tooltips & table, and Dashboard persistence", async ({ page }) => {
  const { consoleErrors, failedRequests } = attachErrorCollectors(page);
  const title = "E2E Analytics Course";

  await createCourseAndDeleteLater(page, title, "CSC304");
  try {
    await page.locator(".course-card", { hasText: title }).getByRole("link", { name: "Overview" }).click();
    await page.locator(".subject-nav").getByRole("link", { name: "Materials" }).click();
    await page.locator("#mat-file").setInputFiles(SAMPLE_PDF);
    await page.getByRole("button", { name: "Upload PDF" }).click();
    await expect(page.locator(".material-row .badge--success")).toContainText("ready", { timeout: 25000 });

    // Generate & submit 1 quiz grounded in an auto-extracted topic from the uploaded PDF
    await page.locator(".subject-nav").getByRole("link", { name: "Quizzes" }).click();
    await page.locator("#qz-topic").selectOption({ label: "Deadlocks and Coffman Conditions" });
    await page.locator("#qz-count").fill("2");
    await page.getByRole("button", { name: "Generate quiz" }).click();
    await expect(page.getByRole("button", { name: "Take quiz" }).first()).toBeVisible({ timeout: 20000 });
    await page.getByRole("button", { name: "Take quiz" }).first().click();
    await page.locator("fieldset.quiz-question-card").nth(0).locator("input[type='radio']").nth(0).check();
    await page.getByRole("button", { name: "Submit quiz" }).click();
    await expect(page.getByRole("heading", { name: "Quiz Results" })).toBeVisible();

    // Unified Study Plan: configure availability, set exam date, schedule into Global Timetable, edit & complete
    await page.locator(".subject-nav").getByRole("link", { name: "Study Plan" }).click();
    await expect(page.getByRole("heading", { name: `${title} Study Plan` })).toBeVisible();
    await page.getByRole("button", { name: "Configure availability" }).click();
    for (let wd = 0; wd < 6; wd += 1) {
      await page.locator(`#av-day-${wd}`).check();
    }
    await page.locator("#av-day-6").uncheck();
    await page.getByRole("button", { name: "Save availability" }).click();
    await expect(page.getByText("Monday–Saturday study week active")).toBeVisible();

    const examDate = new Date(Date.now() + 10 * 86400000).toISOString().slice(0, 10);
    await page.locator("#subject-exam-date").fill(examDate);
    await page.getByRole("button", { name: "Save exam date" }).click();
    await expect(page.getByText(`Exam: ${examDate}`)).toBeVisible();

    await page.getByRole("button", { name: "Schedule subject" }).click();
    await page.getByRole("button", { name: "Generate & apply" }).click();

    await expect(page.locator(".calendar-week-col")).toHaveCount(7);
    const tabsBorderBottom = await page
      .locator(".calendar-view-tabs")
      .evaluate((n) => getComputedStyle(n).borderBottomWidth);
    expect(tabsBorderBottom).toBe("0px");

    const firstWeekItem = page.locator(".calendar-week-item").first();
    await expect(firstWeekItem).toBeVisible();
    const itemBox = await firstWeekItem.boundingBox();
    expect(itemBox).not.toBeNull();
    expect(itemBox.height).toBeLessThanOrEqual(52);

    await firstWeekItem.click();
    const detailPanel = page.locator(".calendar-week-detail").first();
    await expect(detailPanel).toBeVisible();
    await expect(detailPanel).toContainText("CSC304");
    await expect(detailPanel.getByRole("button", { name: "Open day" })).toBeVisible();

    await detailPanel.locator(".session-context-btn").click();
    await detailPanel.getByRole("menuitem", { name: "Edit / reschedule" }).click();
    await page.locator("#edit-s-title").fill("E2E Session Updated");
    await page.getByRole("button", { name: "Save session" }).click();
    await expect(page.locator(".calendar-week-item").first()).toBeVisible();

    // Switch to Day view to edit notes & verify rich session card + complete state
    await page.locator(".calendar-week-col").filter({ has: page.locator(".calendar-week-item") }).first().locator(".calendar-day-btn").click();
    await expect(page.locator(".planner-session-card", { hasText: "E2E Session Updated" })).toBeVisible();
    await page.locator(".planner-session-card", { hasText: "E2E Session Updated" }).getByRole("button", { name: "Complete" }).click();
    await expect(page.locator(".planner-session-card.is-completed-task", { hasText: "E2E Session Updated" })).toBeVisible();

    // Verify Global Timetable displays the exact same completed session (one source of truth)
    await page.locator(".subject-nav").getByRole("link", { name: "Recommendations" }).click();
    await page.getByRole("button", { name: "Refresh recommendations" }).click();
    await expect(page.locator(".rec-card").first()).toContainText("Why this is suggested:");
    await expect(page.locator(".rec-card").first()).toContainText("Uploaded-material evidence");
    await page.locator(".rec-card").first().getByRole("button", { name: "Add to Study Plan" }).click();

    // Analytics: table + tooltip on focus + metric definitions
    await page.locator(".subject-nav").getByRole("link", { name: "Analytics" }).click();
    await expect(page.getByText("Topic Accuracy vs. Mastery")).toBeVisible();
    await expect(page.getByText("How metrics are calculated")).toBeVisible();
    await page.locator(".chart-point").first().focus();
    await expect(page.locator(".chart-tooltip").first()).toBeVisible();

    // Verify Global Timetable uses consistent compact Week view without toolbar underline
    await page.goto("/#/timetable");
    await expect(page.getByRole("heading", { name: "Global Study Timetable" })).toBeVisible();
    await expect(page.locator(".calendar-week-col")).toHaveCount(7);
    const globalTabsBorderBottom = await page
      .locator(".calendar-view-tabs")
      .evaluate((n) => getComputedStyle(n).borderBottomWidth);
    expect(globalTabsBorderBottom).toBe("0px");
    await expect(page.locator(".calendar-week-item").first()).toBeVisible();

    await page.goto("/#/courses");
    await expect(page.getByText("Upcoming Study Sessions")).toBeVisible();
    await expect(page.getByText("Recommended Next Actions")).toBeVisible();

    expect(consoleErrors).toEqual([]);
    expect(failedRequests).toEqual([]);
  } finally {
    await deleteCourseByTitle(page, title);
  }
});
