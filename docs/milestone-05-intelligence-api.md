# SignalIntel — Milestone 05: Market Intelligence REST API Reference

All endpoints require an authenticated session cookie, `X-Organization-ID` header (verified server-side against workspace membership), and `X-CSRF-Token` header for state-changing requests.

## Permissions
- Read endpoints require `Permission.INTELLIGENCE_READ` (`owner`, `admin`, `reviewer`, `member`).
- Run trigger, cancellation, and workflow status updates require `Permission.INTELLIGENCE_REVIEW` (`owner`, `admin`, `reviewer`).

## Endpoints

| Method | Path | Permission | Status | Description |
|---|---|---|---|---|
| `GET` | `/api/v1/intelligence/overview` | `intelligence.read` | `200` | Workspace KPI summary, latest run, and real M04 data coverage |
| `POST` | `/api/v1/intelligence/runs` | `intelligence.review` | `202` | Queue a new intelligence analysis run (`full_analysis`, `category_analysis`, etc.) |
| `GET` | `/api/v1/intelligence/runs` | `intelligence.read` | `200` | Paginated run history for the workspace |
| `GET` | `/api/v1/intelligence/runs/{run_id}` | `intelligence.read` | `200` | Live run progress, stage, coverage, and warnings |
| `POST` | `/api/v1/intelligence/runs/{run_id}/cancel` | `intelligence.review` | `200` | Cancel a `queued` or `running` analysis run |
| `GET` | `/api/v1/intelligence/insights` | `intelligence.read` | `200` | Paginated insights with `category`, `priority`, `competitor_id`, `evidence_support_level` filters |
| `GET` | `/api/v1/intelligence/insights/{insight_id}` | `intelligence.read` | `200` | Full insight payload with observed facts, calculated metrics, AI interpretation, and linked evidence |
| `GET` | `/api/v1/intelligence/trends` | `intelligence.read` | `200` | Detected market trends for the workspace |
| `GET` | `/api/v1/intelligence/trends/{trend_id}` | `intelligence.read` | `200` | Single market trend detail |
| `GET` | `/api/v1/intelligence/pricing/overview` | `intelligence.read` | `200` | Pricing intelligence insights across workspace competitors |
| `GET` | `/api/v1/intelligence/pricing/competitors/{competitor_id}` | `intelligence.read` | `200` | Pricing intelligence insights scoped to one competitor |
| `GET` | `/api/v1/intelligence/product-launches` | `intelligence.read` | `200` | Product launch & newly observed product insights |
| `GET` | `/api/v1/intelligence/sentiment` | `intelligence.read` | `200` | Customer sentiment summaries and insights |
| `GET` | `/api/v1/intelligence/complaints` | `intelligence.read` | `200` | Customer complaint clustering summaries and insights |
| `GET` | `/api/v1/intelligence/opportunities` | `intelligence.read` | `200` | Ranked product opportunities (0–100 deterministic score) |
| `GET` | `/api/v1/intelligence/opportunities/{opportunity_id}` | `intelligence.read` | `200` | Product opportunity detail with 6-dimension score breakdown |
| `PATCH` | `/api/v1/intelligence/opportunities/{opportunity_id}` | `intelligence.review` | `200` | Update workflow status (`new`, `saved`, `in_review`, `accepted`, `dismissed`, `completed`) |
| `GET` | `/api/v1/intelligence/advertising` | `intelligence.read` | `200` | Authorized public advertising intelligence insights |
| `GET` | `/api/v1/intelligence/suppliers` | `intelligence.read` | `200` | Authorized public supplier intelligence insights |
| `GET` | `/api/v1/intelligence/suppliers/{supplier_id}` | `intelligence.read` | `200` | Single supplier intelligence insight detail |
| `GET` | `/api/v1/intelligence/recommendations` | `intelligence.read` | `200` | Strategic business recommendations |
| `GET` | `/api/v1/intelligence/recommendations/{recommendation_id}` | `intelligence.read` | `200` | Single strategic recommendation detail |
| `PATCH` | `/api/v1/intelligence/recommendations/{recommendation_id}` | `intelligence.review` | `200` | Update recommendation workflow status |
