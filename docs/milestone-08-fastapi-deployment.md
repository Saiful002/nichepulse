# Milestone 08 — FastAPI Vercel Deployment (`M08.04`)

> **Status:** Implemented and ASGI entrypoint verified locally (`api.index:app -> 200 OK`); live Vercel deployment `Requires external configuration` & owner approval.

---

## 1. Vercel Python Entrypoint & Configuration
- **Entrypoint:** [apps/api/api/index.py](file:///D:/nichepulse/apps/api/api/index.py) exports the single canonical FastAPI `app` from [apps/api/app/main.py](file:///D:/nichepulse/apps/api/app/main.py) without duplicating routers or bypassing middleware.
- **Vercel Config:** [apps/api/vercel.json](file:///D:/nichepulse/apps/api/vercel.json):
  - `regions`: `["iad1"]` (colocated with Neon/Supabase US-East & Upstash US-East).
  - `functions["api/index.py"]`: `maxDuration: 60`, `memory: 1024`.
  - `rewrites`: routes `/(.*)` to `/api/index.py`.
  - `crons`: `*/15 * * * *` -> `/api/v1/internal/schedules/tick?scope=all`.

---

## 2. Vercel Project Settings (`signalintel-api`)
- **GitHub Repository:** `Saiful002/signalintel`
- **Root Directory:** `apps/api`
- **Runtime:** Vercel Native Python (`requirements.txt` + `pyproject.toml` synchronized; `requires-python = ">=3.12"`).
- **Bundle Size Discipline:** No Celery, no Chromium/Playwright, no PyTorch/SciPy; only lean pure-Python/binary-wheel dependencies (`fastapi`, `sqlalchemy`, `psycopg[binary]`, `redis`, `google-genai`, `reportlab`, `httpx`, `beautifulsoup4`).

---

## 3. Serverless Runtime Behavior
- **Auto-Detection:** `Settings.vercel_runtime` reads Vercel's automatic `VERCEL=1` env var.
- **Production Guards:** Refuses to start in `APP_ENV=production` if:
  - `JWT_SECRET_KEY` is a placeholder or dev key.
  - `AUTH_COOKIE_SECURE` is `false`.
  - `ALLOWED_ORIGINS` contains `*`.
  - `BILLING_ENABLED=true` with `BILLING_PROVIDER=mock`.
  - `VERCEL=true` with `OBJECT_STORAGE_PROVIDER=local`.
- **Health Checks:**
  - `GET /api/v1/health` (liveness, verified `p50=16.08ms`, `p95=18.93ms` locally).
  - `GET /api/v1/health/ready` (PostgreSQL + Redis readiness).
  - `GET /api/v1/internal/ops/readiness` (secret-protected ops diagnostics).
