# Milestone 08 — Vercel Project Configuration (`M08.14`)

> **Status:** Configuration files created and verified locally; Vercel dashboard linking `Requires external configuration`.

---

## 1. Repository Configuration Files
- **Frontend:** [apps/web/vercel.json](file:///D:/nichepulse/apps/web/vercel.json) + [apps/web/next.config.js](file:///D:/nichepulse/apps/web/next.config.js)
- **Backend:** [apps/api/vercel.json](file:///D:/nichepulse/apps/api/vercel.json) + [apps/api/api/index.py](file:///D:/nichepulse/apps/api/api/index.py)

---

## 2. Environment Variable Matrix (`M08.13`)

| Variable | Required | Sensitive | Local Dev | Vercel Preview | Vercel Production |
|---|---|---|---|---|---|
| `APP_ENV` | Yes | No | `development` | `staging` | `production` |
| `FRONTEND_URL` / `BACKEND_URL` | Yes | No | `http://localhost:3000` / `:8000` | Preview URLs | Production HTTPS URLs |
| `ALLOWED_ORIGINS` | Yes | No | `http://localhost:3000` | Preview Frontend URL | `https://www.signalintel.com` |
| `DATABASE_URL` | Yes | **Yes** | Docker Postgres | Neon Preview Pooled URL | Neon Production Pooled URL |
| `DATABASE_DIRECT_URL` | Prod | **Yes** | Docker Postgres | Neon Preview Direct URL | Neon Production Direct URL |
| `DB_USE_NULL_POOL` | Prod | No | `false` | `true` | `true` |
| `REDIS_URL` | Yes | **Yes** | `redis://redis:6379/0` | Upstash Preview `rediss://` | Upstash Production `rediss://` |
| `JWT_SECRET_KEY` | Yes | **Yes** | Dev secret | Unique 64-char secret | Unique 64-char secret |
| `AUTH_COOKIE_SECURE` | Yes | No | `false` | `true` | `true` |
| `GEMINI_API_KEY` | Yes | **Yes** | Dev Gemini key | Preview Gemini key | Production Gemini key |
| `GEMINI_MODEL` | Yes | No | `gemini-3.5-flash-lite` | `gemini-3.5-flash-lite` | `gemini-3.5-flash-lite` |
| `OBJECT_STORAGE_PROVIDER` | Yes | No | `local` | `vercel_blob` | `vercel_blob` |
| `BLOB_READ_WRITE_TOKEN` | Prod | **Yes** | *(empty)* | Preview Blob Token | Production Blob Token |
| `JOB_DISPATCH_MODE` | Yes | No | `redis` | `qstash` | `qstash` |
| `QSTASH_TOKEN` | Prod | **Yes** | *(empty)* | Preview QStash Token | Production QStash Token |
| `CRON_SECRET` / `INTERNAL_JOB_SECRET` | Prod | **Yes** | Dev secret | Unique 48-char secret | Unique 48-char secret |
| `BILLING_ENABLED` / `BILLING_MODE` | Yes | No | `true` / `test` | `true` / `test` | `false` until Paddle Live KYC |
| `PADDLE_API_KEY` / `PADDLE_WEBHOOK_SECRET` | Billing | **Yes** | Sandbox keys | Sandbox keys | Live keys (only after approval) |
| `EMAIL_PROVIDER` / `RESEND_API_KEY` | Yes | **Yes** | `gmail` / `mailpit` | `resend` (test) | `resend` (verified domain) |
| `SENTRY_DSN` | Optional | **Yes** | *(empty)* | Preview DSN | Production DSN |
