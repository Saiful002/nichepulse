# SignalIntel — Milestone 06 Preflight Audit & Integration Strategy

**Date:** 2026-12-31  
**Scope:** Automated Intelligence Reports & Delivery Engine (`M06.01`–`M06.112`)  
**Brand:** SignalIntel (*"Turn Market Signals Into Business Intelligence."*)

---

## 1. Existing Stack & Reusable Components Verified

- **Backend Foundation (M01–M05):** FastAPI, SQLAlchemy 2.x, PostgreSQL 16 (dual-role RLS: `nichepulse_user` migration owner + `nichepulse_app` restricted runtime role), Alembic (`0012_m05_rls_and_grants (head)`), Pydantic v2, Psycopg 3, Redis 7, 63/63 passing Pytest tests.
- **Milestone 05 Intelligence Layer (Reused Directly):**
  - `intelligence_runs`, `intelligence_insights`, `insight_evidence`, `market_trends`, `sentiment_analyses`, `product_opportunities`, `strategic_recommendations`.
  - Milestone 04 `normalized_products`, `price_snapshots`, `detected_changes`, `raw_observations`, and `compute_data_coverage()`.
- **AI Service (Reused Directly):** `GeminiService` (`google-genai` SDK, single configurable `GEMINI_MODEL=gemini-3.5-flash-lite`, live-verified with token tracking in `ai_usage_logs`).
- **Email Service (Extended, Not Duplicated):** `EmailService` (`apps/api/app/services/email_service.py`) already supports `gmail` SMTP (live-configured), `mailpit`, `resend`, and `console` (test outbox). Extended with optional PDF attachment support and report-specific HTML/text templates.
- **Background Processing & Scheduling Pattern (Reused):** Durable Redis `BRPOPLPUSH` workers (`discovery_worker`, `collection_worker`, `intelligence_worker`) + `SECURITY DEFINER` scheduler function pattern (`collection_scheduler.py`) for RLS-safe recurring execution.
- **Frontend:** Next.js 15 App Router, React 19, Tailwind CSS, JavaScript/JSX ONLY (`0` TypeScript files).

## 2. New Dependencies & Technical Choices

- **PDF Generation:** `reportlab>=4.2.0,<5.0.0` — pure-wheel Python PDF engine with zero OS-level Cairo/Pango dependencies, supporting cover pages, headers/footers, page numbers, styled tables, callout boxes, and vector bar/line charts identically on Windows local dev and Linux Docker containers.
- **Timezone Database:** `tzdata>=2024.1` — ensures Python `zoneinfo.ZoneInfo` handles all IANA customer timezones and DST transitions reliably on Windows and Linux.
- **Storage Abstraction:** Local filesystem storage backend (`REPORT_STORAGE_ROOT`, default `/app/storage/reports` in Docker or `./storage/reports` locally) behind a clean `ReportStorageBackend` interface so S3/GCS/R2 object storage can plug in without changing report services. Never exposes filesystem paths to API clients.
- **Signed Download Tokens:** HMAC-SHA256 short-lived expiring tokens (`REPORT_SIGNED_URL_TTL_MINUTES=30`) verified alongside tenant ownership and logged to `audit_logs`.

## 3. Database Extensions (Migrations `0013` & `0014`)

6 new tenant-owned tables (plus system templates supported via nullable `organization_id` with safe RLS policy):
1. `report_templates` (system + custom workspace templates, versioned, immutable once referenced)
2. `reports` (immutable `report_data_snapshot_json`, `version_number`, `parent_report_id`, `html_storage_key`, `pdf_storage_key`, `executive_summary`, `total_pages`, `file_size_bytes`)
3. `report_generation_jobs` (async job status, stage, progress %, retries)
4. `report_schedules` (weekly/monthly/custom recurrence, IANA timezone, deterministic `next_run_at`, `last_execution_key`)
5. `report_recipients` (workspace-scoped verified recipients, primary flag, delivery preferences, active/unsubscribed state)
6. `report_deliveries` (per-recipient delivery tracking, attempt count, provider message ID, honest `queued`/`sent`/`failed`/`delivered`/`bounced` statuses, unique `(organization_id, report_id, recipient_email, schedule_execution_key)`)

Plus `SECURITY DEFINER` function `scheduler_list_due_report_schedules()` for RLS-safe recurring scheduling.

## 4. Integration Plan

1. **Data Assembly:** Query validated M05 records (`intelligence_insights`, `market_trends`, `sentiment_analyses`, `product_opportunities`, `strategic_recommendations`, `insight_evidence`) + M04 price history and `compute_data_coverage()` scoped by workspace, market, competitors, and timezone-aware reporting window; compute period-over-period deltas where prior history exists; freeze into `report_data_snapshot_json`.
2. **Gemini Report Writer:** Single compact structured call (`ReportExecutiveSummaryOutput`) grounded strictly in validated insight IDs wrapped in `<UNTRUSTED_EVIDENCE_DATA>`, with `filter_hallucinated_ids()` and deterministic fallback if Gemini is unavailable.
3. **Rendering & Validation:** Generate matching responsive HTML preview and ReportLab PDF from the frozen snapshot; run PDF quality validation (`%PDF-` header, size <= `REPORT_MAX_PDF_SIZE_MB`, valid page count <= `REPORT_MAX_PAGES`, non-empty content).
4. **Delivery & Entitlements:** Centralized `ReportEntitlementService` preparing Basic ($19), Professional ($49), Custom ($99), and Enterprise ($299) plan limits + usage counters without billing/payments.
