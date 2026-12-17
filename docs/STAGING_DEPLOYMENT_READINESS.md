# IntelliLearn — Staging Deployment Readiness & Zero-Cost Tailscale Funnel Guide

**Date:** 2026-12-17  
**Repository:** `DivyankBaluni/IntelliLearn` (`main`)  
**Scope:** Zero-cost, no-credit-card remote partner access via **Tailscale Funnel** on Windows, alongside our hosting comparison (Vercel Hobby vs. Netlify Free vs. managed containers), security/backup design, and pre-exposure validation checklist.

---

## 1. Selected Zero-Cost Architecture: Local Windows Host + Tailscale Funnel

Because Oracle Cloud requires payment-card verification and neither Vercel Hobby nor Netlify Free can reliably host the full Python/PyTorch/FAISS backend, **Tailscale Funnel** on the existing Windows laptop is the selected **\$0 / no-credit-card** remote-access architecture for partner testing:

- **Cost:** **\$0/month** (Tailscale Personal Free plan includes Funnel; no credit card required).
- **Partner experience:** Partner opens a standard public HTTPS URL (`https://<node>.<tailnet>.ts.net`) in any browser — **no Tailscale installation or account required** for the partner.
- **Persistence & Performance:** FastAPI, PostgreSQL 15+, FAISS indexes, uploaded PDFs, and the Hugging Face model cache (`all-MiniLM-L6-v2`) all remain on local persistent storage with full laptop RAM/CPU (zero 512 MB OOMs, zero ephemeral `/tmp` loss, zero serverless cold starts).
- **Same-origin HTTPS security:** Tailscale Funnel terminates TLS and proxies to `http://127.0.0.1:8010`. Because frontend and `/api/v1/*` share one HTTPS origin, `HttpOnly; Secure; SameSite=Strict` refresh cookies (`intellilearn_refresh`) and CSRF/Origin guards work natively.

```mermaid
flowchart LR
    P["Partner Browser (No Tailscale Needed)"] -->|"HTTPS :443\nhttps://laptop.tailnet.ts.net"| TF["Tailscale Funnel\n(Public HTTPS TLS Termination)"]
    TF -->|"HTTP loopback\n127.0.0.1:8010"| APP["FastAPI + Uvicorn (--workers 1)\nENVIRONMENT=production, AUTH_MODE=jwt\nSERVE_FRONTEND=true, COOKIE_SECURE=true"]
    APP --> VOL["Isolated Local Storage (./data_staging)\n- uploads/<user_id>/<course_id>/*.pdf\n- indexes/<user_id>/<course_id>.faiss"]
    APP --> PG["Local PostgreSQL 15+\nSeparate DB: intellilearn_staging"]
    APP --> LLM["Groq LLM API (HTTPS)"]
    APP --> SMTP["SMTP Provider (e.g. Brevo / Gmail App Password)"]
```

---

## 2. Tailscale Funnel Technical Compatibility Audit

| Concern | Finding in Actual Codebase | Status / Action |
|---|---|---|
| **Loopback binding (`API_HOST=127.0.0.1`)** | `config.py` (`validate_runtime`) requires loopback `API_HOST` in `ENVIRONMENT=production`. Tailscale Funnel proxies to `127.0.0.1:8010`, so FastAPI never needs to expose `0.0.0.0` on the LAN. | **Compatible as-is** |
| **TrustedHost (`ALLOWED_HOSTS`)** | Previously `_allowed_hosts()` in `security.py` hardcoded `localhost`/`127.0.0.1`/`[::1]`, which would reject `Host: <node>.<tailnet>.ts.net` with `400`. | **Fixed:** Added `ALLOWED_HOSTS` setting in `config.py` / `security.py` (wildcard `*` refused in production). |
| **HTTPS Secure Cookies (`intellilearn_refresh`)** | `users/router.py` sets `HttpOnly`, `SameSite=strict`, `Secure=settings.cookie_secure`, `Path=/api/v1/auth`. Over Funnel HTTPS, `COOKIE_SECURE=true` works seamlessly on the same origin. | **Compatible** (`COOKIE_SECURE=true`) |
| **Forwarded headers & rate limiting** | `slowapi` uses `get_remote_address`. Passing `--proxy-headers --forwarded-allow-ips="127.0.0.1"` to Uvicorn ensures forwarded client IP and `https` scheme from local Funnel are respected without trusting external spoofed headers. | **Supported via Uvicorn flags** |
| **Dev/test endpoint lockout** | `is_local_outbox_active()` in `email.py` returns `False` whenever `ENVIRONMENT=production` (and `/api/v1/auth/dev-outbox` returns `404`). Auth rate limit automatically tightens from `200/minute` to `5/15minute`. | **Enforced by `ENVIRONMENT=production`** |
| **FAISS & PDF persistence across restarts** | `FaissVectorStore` persists `.faiss` files atomically under `DATA_DIR/indexes/`; PDFs persist under `DATA_DIR/uploads/`. Startup lifespan sweeps stuck materials and verifies DB/FAISS counts. | **Native on local disk** (`--workers 1`) |
| **Original DB & `.env` isolation** | Do NOT expose `intellilearn_test` or `intellilearn` publicly. Use a dedicated DB (`intellilearn_staging`), dedicated `DATA_DIR=./data_staging`, and dedicated process environment variables (or gitignored `.env.funnel`). | **Preserves existing DBs & `.env`** |

---

## 3. Separate Local Production-Like Setup Instructions (Windows)

> **Never** modify `.env`, `intellilearn`, or `intellilearn_test` for partner Funnel access. Keep a completely separate database and data directory.

### Step 1 — Install & Sign In to Tailscale (One-Time)
1. Install Tailscale for Windows (`https://tailscale.com/download/windows`) and sign in with a free Personal account (no credit card required).
2. In the Tailscale Admin Console → **DNS**, enable **MagicDNS** and **HTTPS Certificates**, and enable **Funnel** in Access Controls (ACL `nodeAttrs` for `funnel`).
3. Note your machine's MagicDNS hostname (e.g., `my-laptop.tail12345.ts.net`):
   ```powershell
   tailscale status --json | ConvertFrom-Json | Select-Object -ExpandProperty Self | Select-Object DNSName
   ```

### Step 2 — Create Dedicated `intellilearn_staging` Database (One-Time)
Create a separate database owned by `intellilearn` (leaving `intellilearn` and `intellilearn_test` untouched):
```powershell
psql -U postgres -c "CREATE DATABASE intellilearn_staging OWNER intellilearn;"
```
Run Alembic migrations against `intellilearn_staging`:
```powershell
$env:DATABASE_URL = "postgresql+psycopg://intellilearn:<PASSWORD>@localhost:5432/intellilearn_staging"
.\.venv\Scripts\alembic.exe -c backend/alembic.ini upgrade head
```

### Step 3 — Configure SMTP (Required in `ENVIRONMENT=production`)
In `ENVIRONMENT=production`, the local dev outbox is disabled (`404`), so real SMTP is required for email verification and password reset (free options with no credit card: **Brevo** free tier 300 emails/day, or a dedicated **Gmail App Password** with 2FA enabled on `smtp.gmail.com:587`).

### Step 4 — Start IntelliLearn in Production-Like Mode (Isolated Process Env)
Generate a strong 64-byte JWT secret once:
```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(64))"
```
Launch Uvicorn in a dedicated PowerShell terminal (without editing `.env`):
```powershell
$hostName = "<your-node>.<your-tailnet>.ts.net"
$env:ENVIRONMENT = "production"
$env:AUTH_MODE = "jwt"
$env:API_HOST = "127.0.0.1"
$env:API_PORT = "8010"
$env:ALLOWED_HOSTS = $hostName
$env:CORS_ORIGINS = "https://$hostName"
$env:FRONTEND_BASE_URL = "https://$hostName"
$env:COOKIE_SECURE = "true"
$env:SERVE_FRONTEND = "true"
$env:DATA_DIR = "./data_staging"
$env:DATABASE_URL = "postgresql+psycopg://intellilearn:<PASSWORD>@localhost:5432/intellilearn_staging"
$env:JWT_SECRET_KEY = "<64-char-random-secret>"
$env:LLM_PROVIDER = "groq"
$env:LLM_MODEL = "<your-groq-model>"
$env:LLM_API_KEY = "<your-groq-api-key>"
$env:SMTP_HOST = "<smtp-host>"
$env:SMTP_PORT = "587"
$env:SMTP_USER = "<smtp-user>"
$env:SMTP_PASSWORD = "<smtp-password>"
$env:SMTP_FROM_EMAIL = "<verified-sender-email>"
$env:PYTHONPATH = "backend"

.\.venv\Scripts\python.exe -m uvicorn app.main:app `
  --app-dir backend `
  --host 127.0.0.1 `
  --port 8010 `
  --workers 1 `
  --proxy-headers `
  --forwarded-allow-ips="127.0.0.1"
```

### Step 5 — Enable & Disable Tailscale Funnel Safely
- **Start Funnel (expose `127.0.0.1:8010` over public HTTPS):**
  ```powershell
  tailscale funnel --bg 8010
  tailscale funnel status
  ```
- **Stop Funnel immediately after partner testing:**
  ```powershell
  tailscale funnel --https=443 off
  tailscale funnel status
  ```
- **Stop FastAPI:** Press `Ctrl+C` in the Uvicorn terminal.

---

## 4. Backup & Recovery Strategy (Local Windows)

1. **PostgreSQL Backup (`intellilearn_staging`):**
   ```powershell
   $ts = Get-Date -Format "yyyyMMdd_HHmmss"
   New-Item -ItemType Directory -Force -Path ".\backups" | Out-Null
   pg_dump -U intellilearn -Fc -f ".\backups\intellilearn_staging_$ts.dump" intellilearn_staging
   ```
   *(Store backups outside the repo or ensure `backups/` is never committed.)*
2. **PDF & FAISS Backup (`./data_staging`):**
   ```powershell
   Compress-Archive -Path ".\data_staging\uploads", ".\data_staging\indexes" -DestinationPath ".\backups\data_staging_$ts.zip"
   ```
3. **FAISS Recovery:** If any `.faiss` index becomes inconsistent after an unexpected power loss, rebuild deterministically from PostgreSQL `document_chunks`:
   ```powershell
   $env:PYTHONPATH = "backend"
   .\.venv\Scripts\python.exe -m app.rag.reindex
   ```

---

## 5. Cloud Hosting Comparison Summary (Vercel vs. Netlify vs. Managed Containers)

For future cloud migration beyond the laptop:

| Platform | Monthly Cost | Can Host Full FastAPI + PyTorch + FAISS? | Key Technical Constraints |
|---|---|---|---|
| **Tailscale Funnel + Local Windows (Selected Now)** | **\$0 (no card)** | **Yes** | Laptop must stay awake while partner tests; single-machine availability. |
| **Vercel Hobby (Fluid Compute)** | \$0 (non-commercial) | **No** (frontend only) | `1,446.5 MB` `site-packages` exceeds 500 MB standard Python limit; read-only root + ephemeral 500 MB `/tmp` loses FAISS & PDFs; serverless breaks `BackgroundTasks`; 4 Active CPU-hrs/mo cap. |
| **Netlify Free** | \$0 (300 credits cap) | **No** (frontend only) | Functions support JS/TS/Go only (no native Python/FastAPI); ~15 GB max bandwidth before site pauses. |
| **Render Free** | \$0 | **No** | 512 MB RAM OOMs on PyTorch + `all-MiniLM-L6-v2`; no persistent disk on free tier. |
| **Fly.io / Railway / Render Standard (2 GB + Disk) + Neon Free** | ~\$12–\$27.50/mo | **Yes** | Best managed cloud upgrade path when always-on 24/7 hosting is needed (requires card). |

---

## 6. Pre-Exposure Security & Validation Checklist

Before sharing the Funnel URL with your partner, confirm:
- [ ] `GET https://<node>.<tailnet>.ts.net/api/v1/health` returns `200 OK` (`db: ok`, `llm_configured: true`).
- [ ] `GET https://<node>.<tailnet>.ts.net/api/v1/auth/dev-outbox` returns `404 Not Found`.
- [ ] `GET https://<node>.<tailnet>.ts.net/api/v1/auth/mode` returns `auth_mode: "jwt"`, `email_delivery_mode: "smtp"`.
- [ ] Registration sends a real SMTP verification email and login sets `intellilearn_refresh` with `HttpOnly; Secure; SameSite=Strict`.
- [ ] Requests with a forged `Host` header are rejected with `400`.
- [ ] Two-account isolation returns `404` on all cross-account resource IDs.
- [ ] Windows Sleep/Hibernate is disabled during partner testing sessions, and `tailscale funnel --https=443 off` is run afterward.
