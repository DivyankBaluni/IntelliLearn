import path from "node:path";
import { expect, test } from "@playwright/test";
import { SCREENSHOT_DIR, attachErrorCollectors } from "./helpers.mjs";

const VIEWPORTS = [
  { name: "1440x900", width: 1440, height: 900 },
  { name: "1366x768", width: 1366, height: 768 },
  { name: "1280x800", width: 1280, height: 800 },
  { name: "768x1024", width: 768, height: 1024 },
  { name: "390x844", width: 390, height: 844 },
];

test("Responsive matrix across 5 viewports and Paper Light / Graphite Dark themes", async ({ page }) => {
  const { consoleErrors, failedRequests } = attachErrorCollectors(page);

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "My subjects" })).toBeVisible();

  for (const theme of ["light", "dark"]) {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.locator(".sidebar__prefs-btn").click();
    await page.locator(`input[name='il-theme'][value='${theme}']`).check();
    await page.keyboard.press("Escape");

    for (const vp of VIEWPORTS) {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await page.goto("/#/courses");
      await expect(page.getByRole("heading", { name: "My subjects" })).toBeVisible();
      const overflowDash = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth + 1,
      );
      expect(overflowDash, `Horizontal overflow on dashboard in ${theme} at ${vp.name}`).toBe(false);
      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, `matrix-${theme}-${vp.name}.png`),
        fullPage: true,
      });

      await page.goto("/#/timetable");
      await expect(page.getByRole("heading", { name: "Global Study Timetable" })).toBeVisible();
      const overflowTt = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth + 1,
      );
      expect(overflowTt, `Horizontal overflow on timetable in ${theme} at ${vp.name}`).toBe(false);
      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, `timetable-${theme}-${vp.name}.png`),
        fullPage: true,
      });
    }
  }

  await page.setViewportSize({ width: 1280, height: 800 });
  expect(consoleErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});
