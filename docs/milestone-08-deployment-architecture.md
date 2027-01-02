# Milestone 08 — Vercel Deployment Architecture (`M08.02`)

> **Status:** Implemented in repository (`Requires external configuration` for live Vercel account linking)  
> **Selected Pattern:** Two Vercel projects linked to the single GitHub monorepo `https://github.com/Saiful002/signalintel.git`.

---

## 1. Architecture Decision: Two Vercel Projects on One Monorepo
Rather than restructuring the working `apps/web` + `apps/api` monorepo or wrapping FastAPI in Node.js, SignalIntel deploys **two Vercel projects** from the same GitHub repository:

1. **SignalIntel Frontend (`signalintel-web`)** — Root Directory: `apps/web` (Next.js 15.1, JavaScript/JSX).
2. **SignalIntel Backend (`signalintel-api`)** — Root Directory: `apps/api` (FastAPI Python ASGI via `api/index.py`).

### Why This Architecture Was Selected
- Preserves 100% of Milestones 01–07 without destructive folder moves.
- Keeps Python dependencies isolated from Node.js builds.
- Allows independent Preview deployments and independent rollback of Frontend vs. Backend.
- Uses Next.js `/api/:path*` same-origin rewrites to `INTERNAL_API_URL` so `HttpOnly` + `SameSite=Lax` auth cookies work reliably without third-party cookie restrictions.

---

## 2. Production Deployment Topology

```mermaid
flowchart LR
  User["Browser / Customer"] --> Edge["Vercel Edge Network (HTTPS)"]
  Edge --> Web["Vercel Project 1: SignalIntel Frontend (apps/web, Next.js JS)"]
  Web -->|"/api/* rewrite (INTERNAL_API_URL)"| Api["Vercel Project 2: SignalIntel Backend (apps/api, FastAPI Python)"]
  Api --> PG["Managed PostgreSQL (Neon / Supabase, Pooled + Direct)"]
  Api --> Redis["Managed Redis (Upstash TLS rediss://)"]
  Api --> Blob["Vercel Blob (Private PDF Reports)"]
  Api --> Gemini["Google Gemini API (gemini-3.5-flash-lite)"]
  Api --> Paddle["Paddle Billing (MoR -> Payoneer USD)"]
  Api --> Resend["Resend Transactional Email"]
  Cron["Vercel Cron (*/15 min)"] -->|"Bearer CRON_SECRET"| Api
  Api -->|"JOB_DISPATCH_MODE=qstash"| QStash["Upstash QStash Durable Queue"]
  QStash -->|"X-Internal-Job-Secret"| Api
```

---

## 3. Environment Separation

| Environment | Git Trigger | Frontend | Backend | Database | Redis | Billing |
|---|---|---|---|---|---|---|
| **Local Dev** | Local working tree | `localhost:3000` | `localhost:8000` | Docker Postgres 16 | Docker Redis 7 | Paddle Sandbox (`test`) |
| **Preview** | PR branches | Vercel Preview URL | Vercel Preview URL | Separate Neon/Supabase Preview Branch | Separate Upstash Preview DB | Paddle Sandbox (`test`) |
| **Production** | `main` branch | `www.signalintel.com` (or Vercel prod URL) | `api.signalintel.com` (or Vercel prod URL) | Production Managed PostgreSQL | Production Upstash Redis | Disabled until Paddle Live KYC + owner approval |
