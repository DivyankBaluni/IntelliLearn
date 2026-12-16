import { expect, test } from "@playwright/test";
import { attachErrorCollectors, createCourseAndDeleteLater, deleteCourseByTitle } from "./helpers.mjs";

test("Shell, navigation, collapsed sidebar branding, drawer Escape/resize, and theme toggle", async ({ page }) => {
  const { consoleErrors, failedRequests } = attachErrorCollectors(page);
  const filterCourse = "E2E Filter Check";

  await page.goto("/");
  await expect(page.locator("#global-status-banner")).toBeHidden();
  await expect(page.locator("#topbar-menu-btn")).toBeHidden();
  await expect(page.getByRole("heading", { name: "My subjects" })).toBeVisible();

  // Course filter input stays compact single-line (not 220px tall) when subjects exist
  await createCourseAndDeleteLater(page, filterCourse, "FLT101");
  try {
    const filterBox = await page.locator("#subjects-filter").boundingBox();
    expect(filterBox).not.toBeNull();
    expect(filterBox.height).toBeLessThanOrEqual(50);
    expect(filterBox.width).toBeLessThanOrEqual(345);
  } finally {
    await deleteCourseByTitle(page, filterCourse);
  }

  // Collapsed sidebar retains clean productMark at rest and reveals expand button on hover/focus
  await page.getByRole("button", { name: "Collapse sidebar" }).click();
  await expect(page.locator("#app-shell")).toHaveClass(/is-sidebar-collapsed/);
  await expect(page.locator(".sidebar__brand")).toBeVisible();
  await expect(page.locator(".sidebar__brand")).toHaveAttribute("title", "IntelliLearn");
  await expect(page.locator(".sidebar__brand svg")).toBeVisible();
  await page.locator(".sidebar__header").hover();
  await page.getByRole("button", { name: "Expand sidebar" }).click();

  // Theme switching
  await page.locator(".sidebar__prefs-btn").click();
  await page.locator("input[name='il-theme'][value='dark']").check();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.locator("input[name='il-theme'][value='light']").check();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.keyboard.press("Escape");

  // Mobile drawer open, Escape focus return, and resize-to-desktop cleanup
  await page.setViewportSize({ width: 390, height: 844 });
  await page.locator("#topbar-menu-btn").click();
  await expect(page.locator("#app-sidebar")).toHaveClass(/is-open/);
  await page.keyboard.press("Escape");
  await expect(page.locator("#app-sidebar")).not.toHaveClass(/is-open/);
  await expect(page.locator("#topbar-menu-btn")).toBeFocused();

  await page.locator("#topbar-menu-btn").click();
  await page.setViewportSize({ width: 1280, height: 800 });
  await expect(page.locator("#shell-backdrop")).toBeHidden();

  expect(consoleErrors).toEqual([]);
  expect(failedRequests).toEqual([]);

  // Error-state verification at end
  await page.goto("/#/courses/00000000-0000-0000-0000-000000000000");
  await expect(page.locator(".error-state")).toBeVisible();
});
