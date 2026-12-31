# SignalIntel — Milestone 06: Email Delivery & Recurring Scheduling Guide

## 1. Email Provider Configuration

SignalIntel reuses the provider-independent `EmailService` (`apps/api/app/services/email_service.py`), extended with PDF attachment support for Milestone 06 reports.

| Environment Variable | Default | Purpose |
|---|---|---|
| `REPORT_EMAIL_ENABLED` | `false` | Master toggle for dispatching report emails |
| `EMAIL_PROVIDER` | `mailpit` | `mailpit`, `gmail` (SMTP), `resend`, or `console` |
| `SMTP_HOST` / `SMTP_PORT` | `mailpit` / `1025` | SMTP server (auto-resolves `smtp.gmail.com:587` for `gmail`) |
| `SMTP_USERNAME` / `SMTP_PASSWORD` | empty | SMTP login / Gmail App Password |
| `REPORT_EMAIL_MAX_ATTACHMENT_MB` | `10` | Max PDF attachment size; larger reports send secure links only |
| `REPORT_SIGNED_URL_TTL_MINUTES` | `30` | Expiration window for HMAC-SHA256 email download links |
| `REPORT_EMAIL_MAX_RETRIES` | `3` | Maximum manual/automated retry attempts per delivery |

> **Honest Delivery Status:** Accepting a message over SMTP or provider API marks `delivery_status = "sent"`, never `"delivered"`. `"delivered"` and `"bounced"` are reserved for confirmed provider webhook callbacks.

## 2. Background Workers & Scheduler

Two dedicated containers run in `docker-compose.yml`:
- `signalintel-report-worker` (`python -m app.workers.report_worker`): Consumes `signalintel:reports:queue` via durable `BRPOPLPUSH`, recovers stale jobs on restart, generates HTML & PDF into shared volume `signalintel_reports_data` (`/app/storage/reports`), and dispatches report emails.
- `signalintel-report-scheduler` (`python -m app.workers.report_scheduler`): Polls every `REPORT_SCHEDULER_INTERVAL_SECONDS` (default `60s`), invokes PostgreSQL `SECURITY DEFINER` function `scheduler_list_due_report_schedules()`, opens a strictly tenant-scoped RLS session per due schedule, and enforces deterministic `schedule_execution_key` idempotency to prevent duplicate runs across restarts.

## 3. Timezone & Month-End Handling

- All schedules store an explicit IANA timezone (e.g., `America/New_York`, `Asia/Dhaka`, `UTC`) validated via Python `zoneinfo.ZoneInfo` + `tzdata`.
- Monthly schedules configured for day `29`–`31` automatically clamp to the last valid calendar day of shorter months (e.g., February 28/29).
- All database timestamps are stored in UTC.
