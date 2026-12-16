import { expect, test } from "@playwright/test";
import { attachErrorCollectors, createCourseAndDeleteLater, deleteCourseByTitle } from "./helpers.mjs";

async function registerIfNeeded(request, email, displayName, password) {
  const res = await request.post("/api/v1/auth/register", {
    headers: { "X-IntelliLearn-Client": "web" },
    data: { email, display_name: displayName, password },
  });
  expect([201, 409]).toContain(res.status());
}

async function signInViaUi(page, email, password, expectedName) {
  await page.goto("/#/login");
  await expect(page.getByRole("heading", { name: "Sign in to IntelliLearn" })).toBeVisible();
  await page.locator("#auth-login-email").fill(email);
  await page.locator("#auth-login-password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "My subjects" })).toBeVisible();
  await expect(page.locator(".sidebar__prefs-btn")).toContainText(expectedName);
}

test("Two-account JWT browser isolation, logout clearing, and refresh persistence", async ({ page, request }) => {
  const { consoleErrors, failedRequests } = attachErrorCollectors(page);
  const aliceEmail = "alice.sec@intellilearn.test";
  const bobEmail = "bob.sec@intellilearn.test";
  const alicePw = "AliceBrowserSecure!2026";
  const bobPw = "BobBrowserSecure!2026";
  const aliceSubject = `Alice OS ${Date.now()}`;
  const bobSubject = `Bob Networks ${Date.now()}`;

  await registerIfNeeded(request, aliceEmail, "Alice Sec", alicePw);
  await registerIfNeeded(request, bobEmail, "Bob Sec", bobPw);

  // 1. Alice signs in and creates her private subject
  await signInViaUi(page, aliceEmail, alicePw, "Alice Sec");
  await expect(page.locator(".sidebar__signout-btn")).toHaveCount(0);
  await createCourseAndDeleteLater(page, aliceSubject, "A101");

  // Reload browser as Alice -> refresh cookie restores Alice's session and her subject only
  await page.reload();
  await expect(page.getByRole("heading", { name: aliceSubject })).toBeVisible();
  await expect(page.locator(".sidebar__prefs-btn")).toContainText("Alice Sec");

  // Verify canonical Analytics works for Alice and renders consistent cards across reload
  await page.locator(".course-card", { hasText: aliceSubject }).getByRole("link", { name: "Overview" }).click();
  await page.locator(".subject-nav").getByRole("link", { name: "Analytics" }).click();
  await expect(page.getByText("Average Mastery")).toBeVisible();
  await expect(page.getByText("Weakest Topics & Revision Focus")).toBeVisible();
  const aliceAnalyticsPath = new URL(page.url()).hash;

  // Verify static JS module serves Cache-Control: no-cache (prevents stale analytics view)
  const jsResp = await request.get("/js/pages/analytics.js");
  expect(jsResp.headers()["cache-control"]).toContain("no-cache");

  // 2. Alice signs out from the accessible Account menu & Browser Back does NOT expose Alice's workspace
  await page.locator(".topbar__account-btn").click();
  await expect(page.locator("#prefs-popover")).toContainText("Alice Sec");
  await expect(page.locator(".account-menu__signout-btn")).toHaveCount(1);
  await page.locator("#prefs-popover .account-menu__signout-btn").click();
  await expect(page.getByRole("heading", { name: "Sign in to IntelliLearn" })).toBeVisible();
  await expect(page.locator("#app-sidebar")).toBeHidden();
  await page.goBack();
  await expect(page.getByRole("heading", { name: "Sign in to IntelliLearn" })).toBeVisible();
  await expect(page.getByRole("heading", { name: aliceSubject })).toHaveCount(0);
  await expect(page.locator("#app-sidebar")).toBeHidden();

  // 3. Bob signs in -> must NOT see Alice's subject or Alice's analytics
  await signInViaUi(page, bobEmail, bobPw, "Bob Sec");
  await expect(page.getByRole("heading", { name: aliceSubject })).toHaveCount(0);
  await expect(page.locator("#app-sidebar")).not.toContainText(aliceSubject);
  await page.goto(`/${aliceAnalyticsPath}`);
  await expect(page.locator(".error-state")).toBeVisible();
  await page.goto("/#/courses");

  await createCourseAndDeleteLater(page, bobSubject, "B202");
  await page.reload();
  await expect(page.getByRole("heading", { name: bobSubject })).toBeVisible();
  await expect(page.getByRole("heading", { name: aliceSubject })).toHaveCount(0);

  // Clean up Bob's subject and sign out via sidebar identity profile menu
  await deleteCourseByTitle(page, bobSubject);
  await expect(page.locator(".sidebar__signout-btn")).toHaveCount(0);
  await page.locator(".sidebar__prefs-btn").click();
  await page.locator("#prefs-popover .account-menu__signout-btn").click();
  await expect(page.getByRole("heading", { name: "Sign in to IntelliLearn" })).toBeVisible();

  // Clean up Alice's subject
  await signInViaUi(page, aliceEmail, alicePw, "Alice Sec");
  await expect(page.getByRole("heading", { name: bobSubject })).toHaveCount(0);
  await deleteCourseByTitle(page, aliceSubject);
  await page.locator(".sidebar__prefs-btn").click();
  await page.locator("#prefs-popover .account-menu__signout-btn").click();

  const unexpectedErrors = consoleErrors.filter((e) => !e.includes("status of 404"));
  expect(unexpectedErrors).toEqual([]);
  const non404Failed = failedRequests.filter((f) => !f.startsWith("404 "));
  expect(non404Failed).toEqual([]);
});

test("Issue 5: auth-first root routing, deep-link restore, public auth pages, and invalid refresh", async ({ page, context }) => {
  const consoleErrors = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });

  // 1. Fresh browser visiting root "/" and "/index.html" lands on login without sidebar chrome
  await page.goto("/index.html");
  await expect(page.getByRole("heading", { name: "Sign in to IntelliLearn" })).toBeVisible();
  await expect(page.locator("#app-sidebar")).toBeHidden();
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Sign in to IntelliLearn" })).toBeVisible();
  await expect(page.locator("#app-sidebar")).toBeHidden();

  // 2. Direct navigation to public auth routes works without auth
  await page.goto("/#/register");
  await expect(page.getByRole("heading", { name: "Create your account" })).toBeVisible();
  await page.goto("/#/verify-email");
  await expect(page.getByRole("heading", { name: "Verify your email" })).toBeVisible();

  // 3. Direct navigation to protected #/timetable while logged out redirects to login, then restores on login
  await page.goto("/#/timetable");
  await expect(page.getByRole("heading", { name: "Sign in to IntelliLearn" })).toBeVisible();
  await page.locator("#auth-login-email").fill("alice.sec@intellilearn.test");
  await page.locator("#auth-login-password").fill("AliceBrowserSecure!2026");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Global Study Timetable" })).toBeVisible();

  // 4. Reload restores authenticated timetable & root "/" goes to dashboard when authenticated
  await page.reload();
  await expect(page.getByRole("heading", { name: "Global Study Timetable" })).toBeVisible();
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "My subjects" })).toBeVisible();

  // 5. Invalid/missing refresh cookie on reload triggers 401 on /auth/refresh and falls back cleanly to login
  const refresh401Promise = page.waitForResponse(
    (r) => r.url().includes("/api/v1/auth/refresh") && r.status() === 401,
  );
  await context.clearCookies();
  await page.reload();
  await refresh401Promise;
  await expect(page.getByRole("heading", { name: "Sign in to IntelliLearn" })).toBeVisible();
  await expect(page.locator("#app-sidebar")).toBeHidden();

  // 6. Unavailable backend on /api/v1/auth/mode fails closed to login without infinite "Checking session…"
  await page.route("**/api/v1/auth/mode", (route) => route.abort());
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Sign in to IntelliLearn" })).toBeVisible();
  await expect(page.getByText("Checking session…")).toHaveCount(0);
  await expect(page.locator(".auth-error").first()).toBeVisible();
  await page.unroute("**/api/v1/auth/mode");

  const unexpectedErrors = consoleErrors.filter(
    (e) => !e.includes("401 (Unauthorized)") && !e.includes("ERR_FAILED"),
  );
  expect(unexpectedErrors).toEqual([]);
});
