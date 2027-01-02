# Milestone 08 — Cost Management Framework (`M08.27`)

> **Status:** Code-level Gemini budget guardrails implemented and unit-tested; cloud billing alerts `Requires external configuration`.

---

## 1. Cost Components & Early-Stage Monthly Estimates (Beta / Initial Launch)
*Note: Figures below are **estimated forecasts**, not actual billed charges.*

| Component | Recommended Tier (Beta) | Estimated Monthly Cost | Cost Control Lever |
|---|---|---|---|
| **Vercel (Web + API)** | Pro (required for 15-min Crons & commercial SaaS) | ~$20 / seat | Spend Management cap in Vercel Dashboard |
| **Neon PostgreSQL** | Launch / Scale | ~$0–$19 | Auto-suspend on Preview branches; `NullPool` |
| **Upstash Redis + QStash** | Pay-as-you-go | ~$0–$10 | Short TTLs, 15-min dedupe buckets |
| **Vercel Blob Storage** | Pay-as-you-go | ~$0–$5 | `REPORT_RETENTION_DAYS=365`, 25 MB max PDF |
| **Google Gemini API** | `gemini-3.5-flash-lite` | ~$5–$50 (usage-based) | `GEMINI_DAILY_BUDGET_USD=10`, `GEMINI_MONTHLY_BUDGET_USD=200`, `GEMINI_ORG_DAILY_BUDGET_USD=2` |
| **Resend Email** | Free / Pro | $0–$20 | Transactional + scheduled reports only |
| **Sentry Monitoring** | Developer / Team | $0–$26 | `SENTRY_TRACES_SAMPLE_RATE=0.1` |

---

## 2. Unit Economics & Tracking Distinction
- **Estimated Cost:** Deterministically calculated per Gemini call in `AIUsageLog.estimated_cost_usd` (`GEMINI_INPUT_PRICE_PER_1M_USD` / `GEMINI_OUTPUT_PRICE_PER_1M_USD`).
- **Actual Billed Cost:** Tracked from provider invoices (Vercel, Neon, Upstash, Google Cloud, Resend, Paddle). Never equate token estimates with actual billed invoices.
- **Per-Plan Gross Margin Protection:** Basic ($19/mo) and Professional ($49/mo) quotas in M07 (`max_competitors`, `max_ai_discovery_runs`, `max_reports_per_month`) combined with `GEMINI_ORG_DAILY_BUDGET_USD` cap per-tenant COGS well below subscription revenue.
