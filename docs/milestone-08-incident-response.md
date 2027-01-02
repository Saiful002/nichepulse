# Milestone 08 — Incident Response & Operations Runbooks (`M08.29`)

> **Status:** Completed and documented.

---

## 1. Severity Levels & Response Workflow

```mermaid
flowchart LR
  Alert["Alert (Sentry / Vercel / DB / Webhook)"] --> Triage["Assign Severity (SEV1–SEV4)"]
  Triage --> Mitigate["Execute Runbook (Rollback / Kill-Switch / Throttle)"]
  Mitigate --> Verify["Verify /api/v1/health/ready & Customer Flow"]
  Verify --> Postmortem["Document Root Cause & Preventive Fix"]
```

- **SEV1 (Critical):** Production down, auth broken, suspected tenant data breach, or payment corruption -> Immediate response (`< 30 min`).
- **SEV2 (High):** Gemini/report pipeline down, webhook processing stalled, elevated 5xx -> Response `< 2 hours`.
- **SEV3 (Medium):** Single source adapter failing, non-critical UI bug -> Next business day.
- **SEV4 (Low):** Cosmetic or documentation issue -> Backlog.

---

## 2. Operational Runbooks (12 Core Scenarios)
1. **Frontend Unavailable:** Check Vercel Status & `signalintel-web` Deployments -> Promote last known good deployment.
2. **Backend Unavailable:** Check `signalintel-api` function logs & `/api/v1/health` -> Roll back Vercel deployment or revert last env var change.
3. **Database Unavailable:** Check Neon status & connection saturation -> Verify `DB_USE_NULL_POOL=true`; fail over or restore branch if corrupted.
4. **Redis Unavailable:** Check Upstash status; cache degrades safely to PostgreSQL; monitor auth rate-limit behavior (`RATE_LIMIT_FAIL_CLOSED_IN_PROD`).
5. **Background Jobs Stuck:** Inspect QStash Dead-Letter Queue & PostgreSQL job status tables -> Replay failed messages after fixing root cause.
6. **Gemini API Unavailable:** Confirm `GeminiServiceError` retryable classification; pause scheduled intelligence runs until Google API recovers (never switch AI providers).
7. **Email Provider Failure:** Check Resend dashboard & DNS SPF/DKIM status -> Retry failed `report_deliveries` rows once resolved.
8. **Payment Webhook Failure:** Check Paddle Webhook logs & `webhook_events` table -> Verify `PADDLE_WEBHOOK_SECRET`, replay missed events, run subscription reconciliation.
9. **Data Collection Failure:** Check `source_policies` & target robots/HTTP status -> Pause failing source; never bypass anti-bot protections.
10. **Suspected Data Breach:** Immediately revoke active sessions (`user_sessions`), rotate `JWT_SECRET_KEY` and affected provider keys, audit `audit_logs`, notify affected organizations.
11. **Unexpected AI API Spending:** Lower `GEMINI_DAILY_BUDGET_USD` / `GEMINI_ORG_DAILY_BUDGET_USD` (or set `0` + rotate key if compromised) -> Inspect `ai_usage_logs` by `organization_id`.
12. **Database Restoration:** Restore Neon snapshot/PITR to an isolated branch -> Verify schema, RLS, and row counts -> Cut over `DATABASE_URL` only after owner approval.
