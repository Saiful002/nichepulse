# Milestone 08 — Monitoring & Observability (`M08.18`)

> **Status:** Structured logging + secret redaction + optional Sentry hook implemented and unit-tested; Sentry DSN & alert channels `Requires external configuration`.

---

## 1. Observability Architecture

```mermaid
flowchart LR
  Web["Vercel Frontend"] --> VO["Vercel Observability / Analytics"]
  Api["Vercel FastAPI"] --> Logs["Structured JSON Logs (service, env, request_id, redacted)"]
  Api -->|"SENTRY_DSN"| Sentry["Sentry (Exceptions + Traces, send_default_pii=False)"]
  PG["Neon PostgreSQL"] --> DBMon["Neon Metrics (Connections, Query Latency, Storage)"]
  Redis["Upstash Redis"] --> RMon["Upstash Metrics (Ops/s, Latency, Errors)"]
  Sentry --> Alerts["Owner Alerts (Email / Slack)"]
  VO --> Alerts
```

---

## 2. Implemented Controls
- **Structured JSON Logging (`apps/api/app/core/logging.py`):** Every log includes `timestamp`, `level`, `service="signalintel-api"`, `environment`, `request_id`, `module`, `logger`, and `message`.
- **Automatic Secret Redaction:** `redact_secrets()` masks `Bearer`, `AIza...`, `pdl_...`, `sk_...`, `whsec_...`, and `re_...` tokens before emission.
- **Sentry Hook (`apps/api/app/core/observability.py`):** Automatically activates when `SENTRY_DSN` is set (`send_default_pii=False`, FastAPI + SQLAlchemy integrations).

---

## 3. Recommended Production Alert Rules
1. **Downtime:** `/api/v1/health` non-200 for >2 minutes.
2. **Elevated 5xx Rate:** >2% of API requests returning 5xx over 5 minutes.
3. **Database / Redis Health:** `/api/v1/health/ready` returning 503.
4. **Webhook Failures:** Any `webhook_events` row entering `failed` or dead-letter status.
5. **AI Spend Anomaly:** Daily Gemini estimated spend exceeding 80% of `GEMINI_DAILY_BUDGET_USD`.
