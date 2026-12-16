import { expect, test } from "@playwright/test";
import {
  SAMPLE_PDF,
  attachErrorCollectors,
  createCourseAndDeleteLater,
  deleteCourseByTitle,
} from "./helpers.mjs";

test("Courses, topics, prerequisites, PDF ingestion, Study Partner composer & conversation CRUD", async ({ page }) => {
  const { consoleErrors, failedRequests } = attachErrorCollectors(page);
  const title = "E2E Study Partner Course";

  await createCourseAndDeleteLater(page, title, "CSC302");
  try {
    await page.getByRole("link", { name: "Overview" }).first().click();
    await page.getByRole("button", { name: "Add topic" }).click();
    await page.locator("#topic-title").fill("Deadlocks");
    await page.getByRole("button", { name: "Add topic" }).last().click();

    await page.getByRole("button", { name: "Add topic" }).click();
    await page.locator("#topic-title").fill("Paging");
    await page.getByRole("button", { name: "Add topic" }).last().click();

    // Edit topic + prerequisite
    const pagingRow = page.locator(".topic-row", { hasText: "Paging" });
    await pagingRow.getByRole("button", { name: "Edit" }).click();
    await page.locator("#edit-topic-title").fill("Virtual Memory Paging");
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("Virtual Memory Paging")).toBeVisible();

    const deadlockRow = page.locator(".topic-row", { hasText: "Deadlocks" });
    await deadlockRow.getByRole("button", { name: "Prerequisites" }).click();
    await page.locator(".modal label", { hasText: "Virtual Memory Paging" }).locator("input").check();
    await page.getByRole("button", { name: "Save prerequisites" }).click();
    await expect(deadlockRow.getByText("1 prereq(s)")).toBeVisible();

    // Upload PDF
    await page.locator(".subject-nav").getByRole("link", { name: "Materials" }).click();
    await page.locator("#mat-file").setInputFiles(SAMPLE_PDF);
    await page.locator("#mat-topic").selectOption({ label: "Deadlocks" });
    await page.getByRole("button", { name: "Upload PDF" }).click();
    await expect(page.locator(".material-row .badge--success")).toContainText("ready", { timeout: 45000 });

    // Study Partner composer bounds & keyboard + conversation CRUD
    await page.locator(".subject-nav").getByRole("link", { name: "Study Partner" }).click();
    const textarea = page.locator("#sp-question");
    const init = await textarea.evaluate((el) => ({
      resize: getComputedStyle(el).resize,
      height: el.getBoundingClientRect().height,
    }));
    expect(init.resize).toBe("none");
    expect(init.height).toBeGreaterThanOrEqual(42);
    expect(init.height).toBeLessThanOrEqual(52);

    await textarea.fill(Array.from({ length: 15 }, (_, i) => `Line ${i + 1}`).join("\n"));
    const capped = await textarea.evaluate((el) => ({
      height: el.getBoundingClientRect().height,
      overflowY: getComputedStyle(el).overflowY,
    }));
    expect(capped.height).toBeLessThanOrEqual(182);
    expect(capped.overflowY).toBe("auto");

    await textarea.fill("What are Coffman conditions?");
    await textarea.press("Shift+Enter");
    expect(await textarea.inputValue()).toContain("\n");
    await textarea.press("Enter");
    await expect(page.locator(".sp-msg--assistant").first()).toBeVisible({ timeout: 15000 });

    // Reload persistence
    await page.reload();
    await expect(page.locator(".sp-msg--assistant").first()).toBeVisible();

    // Conversation CRUD
    await page.getByRole("button", { name: "New conversation" }).click();
    await expect(page.locator(".sp-conv-item")).toHaveCount(2);
    await page.locator(".sp-conv-item.is-active button[title='Rename conversation']").click();
    await page.locator("#conv-rename").fill("E2E Renamed");
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.locator(".sp-conv-item", { hasText: "E2E Renamed" })).toBeVisible();
    await page.locator(".sp-conv-item", { hasText: "E2E Renamed" }).locator("button[title='Delete conversation']").click();
    await page.getByRole("button", { name: "Delete" }).last().click();
    await expect(page.locator(".sp-conv-item")).toHaveCount(1);

    expect(consoleErrors).toEqual([]);
    expect(failedRequests).toEqual([]);
  } finally {
    await deleteCourseByTitle(page, title);
  }
});
