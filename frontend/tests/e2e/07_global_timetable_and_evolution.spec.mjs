import { expect, test } from "@playwright/test";

test("Global timetable, Day/Week/Month calendar navigation, availability modal, and responsive viewports", async ({ page }) => {
  const consoleErrors = [];
  const failedRequests = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("response", (res) => {
    if (res.status() >= 500) failedRequests.push(`${res.status()} ${res.url()}`);
  });

  await page.goto("/#/timetable");
  await expect(page.getByRole("heading", { name: "Global Study Timetable" })).toBeVisible();

  // Default Week view shows 7 days (Mon-Sun) + supports Next/Prev + Month + Day views
  await expect(page.locator(".calendar-week-col")).toHaveCount(7);
  await page.getByRole("button", { name: "Next period" }).click();
  await page.getByRole("button", { name: "Today", exact: true }).click();
  await page.getByRole("tab", { name: "Month" }).click();
  await expect(page.locator(".calendar-month-head")).toHaveCount(7);
  await page.getByRole("tab", { name: "Day" }).click();
  await expect(page.locator(".plan-date-heading")).toBeVisible();
  await page.getByRole("tab", { name: "Week (Mon–Sun)" }).click();

  // Open Configure availability modal
  await page.getByRole("button", { name: "Configure availability" }).click();
  await expect(page.getByRole("heading", { name: "Configure Study Availability" })).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();

  // Check responsive viewports (no horizontal overflow) across Week and Month views
  for (const vp of [
    { width: 1440, height: 900 },
    { width: 1366, height: 768 },
    { width: 768, height: 1024 },
    { width: 390, height: 844 },
  ]) {
    await page.setViewportSize(vp);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 1,
    );
    expect(overflow, `Horizontal overflow at ${vp.width}x${vp.height}`).toBe(false);
  }

  expect(consoleErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});
