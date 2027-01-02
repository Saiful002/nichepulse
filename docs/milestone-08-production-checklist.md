# Milestone 08 — Final Production Deployment Checklist (`M08.30`)

## Frontend Checklist (`signalintel-web`)
- [x] Next.js 15 JS/JSX production build verified locally (`35/35 routes`, `0` TypeScript files).
- [x] `apps/web/vercel.json` and conditional `next.config.js` configured.
- [ ] Vercel project connected to `Saiful002/signalintel` (`Root Directory: apps/web`).
- [ ] Production environment variables (`INTERNAL_API_URL`, `NEXT_PUBLIC_API_URL`) set.
- [ ] Custom domain verified & HTTPS enabled.
- [ ] Live authentication & Sentry error monitoring verified.

## Backend Checklist (`signalintel-api`)
- [x] Canonical FastAPI ASGI entrypoint (`apps/api/api/index.py`) verified (`200 OK`).
- [x] `apps/api/vercel.json` configured (`iad1`, `maxDuration: 60`, `memory: 1024`, 15-min Cron).
- [x] Production config security validators & log secret redaction verified (`80 passed`).
- [ ] Vercel project connected to `Saiful002/signalintel` (`Root Directory: apps/api`).
- [ ] Production environment variables set (DB, Redis, Gemini, Blob, QStash, Resend, Cron secret).
- [ ] Live `/api/v1/health/ready` & `/api/v1/internal/ops/readiness` verified.

## Database Checklist
- [x] Serverless `NullPool` + `statement_timeout` + `DATABASE_DIRECT_URL` implemented and tested.
- [x] All 16 Alembic migrations (`0001`–`0016_m07_rls_and_grants`) & RLS verified locally.
- [ ] Production Neon/Supabase PostgreSQL provisioned (`us-east-1`).
- [ ] Production migrations applied via `DATABASE_DIRECT_URL` & RLS verified.
- [ ] Automated PITR backup & non-destructive recovery drill completed.

## Background Processing & Scheduling Checklist
- [x] Durable dispatcher (`job_dispatcher_service.py`) & protected `/api/v1/internal/*` endpoints verified.
- [x] NewsLM 15-minute schedule (`Bangladesh` + `International`, recent & past) preserved.
- [ ] Upstash QStash & Vercel Pro Cron (`CRON_SECRET`) configured in production.

## Security & Commercial Checklist
- [x] Secret scan (`0` matches), zero TypeScript (`0` files), Ruff (`0` errors), CSRF/CORS/SSRF/RLS verified.
- [x] Paddle Sandbox live checkout verified (`txn_01mbajdw1ne0g57cp2vkrma7z9`).
- [ ] Terms of Service, Privacy Policy, and Refund Policy published.
- [ ] Paddle Live KYC + domain approval + Payoneer USD payout connected.
- [ ] Explicit owner sign-off for Production Launch & Live Billing activation.
