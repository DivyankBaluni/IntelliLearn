# IntelliLearn — Manual Testing Guide (`main`)

Use this guide to safely start the `main` checkout against the isolated `intellilearn_test` database and manually test account registration, verification, isolation, and core student workflows without modifying the `intellilearn` database or `.env`.

---

## 1. Safe Local Launch (`intellilearn_test` + `AUTH_MODE=jwt`)

Run from `C:\Users\hp\OneDrive\Desktop\Divyank\Projects\IntelliLearn\backend`:

```powershell
Set-Location 'C:\Users\hp\OneDrive\Desktop\Divyank\Projects\IntelliLearn\backend'
$testUrl = (Select-String -Path '..\.env' -Pattern '^TEST_DATABASE_URL=').Line.Substring('TEST_DATABASE_URL='.Length).Trim()
$env:DATABASE_URL = $testUrl
$env:TEST_DATABASE_URL = $testUrl
$env:ENVIRONMENT = 'test'
$env:AUTH_MODE = 'jwt'
$env:SERVE_FRONTEND = 'true'
$env:JWT_SECRET_KEY = [Convert]::ToBase64String([System.Security.Cryptography.RandomNumberGenerator]::GetBytes(36))
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

> [!IMPORTANT]
> Always open **`http://127.0.0.1:8010/#/login`** (served by FastAPI). Do **not** use VS Code / Antigravity static Live Server on port `5500` for runtime use—port `5500` renders the intentional `Unsupported Preview Origin` block with a link back to `127.0.0.1:8010/#/login`.

Verify server readiness:
- Health: `GET http://127.0.0.1:8010/api/v1/health` -> `200 {"status":"ok","db":"ok",...}`
- Auth mode: `GET http://127.0.0.1:8010/api/v1/auth/mode` -> `auth_mode: "jwt"`, `email_delivery_mode: "local_outbox"`

---

## 2. Account Creation, Verification & Recovery Walkthrough

1. Open **`http://127.0.0.1:8010/`** in a clean browser window. Confirm it lands on **`#/login`** with no sidebar visible.
2. Click **Create account** (`#/register`):
   - Confirm `"Local test mode"` notice explains that SMTP is not configured locally and tokens go to the Local Verification Outbox and `data/tmp/dev_outbox.txt` (not Gmail).
   - Register a new test account (12+ char password).
   - Click **Verify account now** in the Local Outbox box (or **Copy token** -> paste on `#/verify-email`).
3. Attempt to sign in before verifying -> confirm it is blocked (`403`). After verifying -> confirm sign in succeeds and lands on **My subjects**.
4. Test **Forgot password?** (`#/forgot-password`):
   - Submit your email, verify the Local Outbox displays **Reset password now**, click it -> confirm `#/reset-password` opens with the token prefilled, set a new 12+ char password, and sign in with it.
5. Reload the browser (`F5`) -> confirm you remain signed in cleanly.
6. Open the **Account menu** (top-right / sidebar footer) -> confirm **Sign out** appears once inside the menu, click **Sign out**, then press Browser **Back** -> confirm no previous user content appears.

---

## 3. Core Student Journey Checklist

1. **Subject & PDF Processing:**
   - Create a subject (with a future Target exam date).
   - Open **Materials**: try a `.txt` file (`415` error) and an empty PDF (`failed` status), then upload a multi-topic academic PDF and wait for `ready`.
   - Verify meaningful topics were extracted automatically (no silent `General` bucket) and re-uploading the exact same PDF returns a clear duplicate (`409`) notice.
2. **Study Partner & Toasts:**
   - Switch directly from Materials (even after an error toast) to **Study Partner** -> confirm previous-page toasts cleared and the **Ask** button is unobstructed.
   - Ask a question covered in your PDF -> verify cited page references (`Grounded`).
   - Ask an unrelated question (*"What is the capital of Mars?"*) -> verify `Not covered / Ungrounded` refusal.
3. **Quizzes, Mastery & Recommendations:**
   - Generate and submit a 2–5 question quiz; inspect explanations and **"Explain in Study Partner"** handoff.
   - Open **Analytics** -> verify unused `General` does not appear, unassessed topics show `0%` empty bars (not `50%`), and expand **"View all topics"**.
   - Open **Recommendations** (`What to Study Next`) -> verify categories (`Start here`, `Exam preparation`), uploaded-material evidence, and action buttons (`Practice Quiz`, `Add to Study Plan`).
4. **Study Plan & Global Timetable:**
   - Configure availability (e.g., Mon–Sat), click **Schedule subject** -> **Generate & apply**.
   - Click a compact entry in Week view to inspect the inline detail panel cleanly, mark 1 session **Complete**, run **Adjust from today** -> **Confirm & apply changes**, and confirm the completed session stays preserved.
   - Switch between **Day**, **Week (Mon–Sun)**, **Month**, **Paper Light / Graphite Dark**, and narrow mobile width (`390×844`).
5. **Two-Account Isolation:**
   - Sign out from Account A, register/verify/sign in as Account B, and confirm Account B sees an empty private workspace with zero subjects, materials, conversations, recommendations, or timetable sessions from Account A.

---

## 4. Running Automated Tests Safely

Remember to pass `ENVIRONMENT=test` and `DATABASE_URL=$TEST_DATABASE_URL` when running backend `pytest` or Playwright so `main/.env` (`ENVIRONMENT=development`) never targets the `intellilearn` database:

```powershell
# Backend lint, types, migrations, and pytest (uses intellilearn_test)
Set-Location 'C:\Users\hp\OneDrive\Desktop\Divyank\Projects\IntelliLearn\backend'
$env:TEST_DATABASE_URL = (Select-String -Path '..\.env' -Pattern '^TEST_DATABASE_URL=').Line.Substring('TEST_DATABASE_URL='.Length).Trim()
$env:DATABASE_URL = $env:TEST_DATABASE_URL
$env:ENVIRONMENT = 'test'
..\.venv\Scripts\python.exe -m alembic check
..\.venv\Scripts\python.exe -m ruff check app tests
..\.venv\Scripts\python.exe -m ruff format --check app tests
..\.venv\Scripts\python.exe -m mypy app
..\.venv\Scripts\python.exe -m pytest -q

# Frontend syntax, Node unit tests, and Playwright suites (01-07)
Set-Location 'C:\Users\hp\OneDrive\Desktop\Divyank\Projects\IntelliLearn\frontend'
Get-ChildItem js -Recurse -Filter *.js | ForEach-Object { node --check $_.FullName }
node --test tests\*.test.mjs
npx playwright test
```
