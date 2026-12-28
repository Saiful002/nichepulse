# SignalIntel — Competitor Management (Milestone 03)

## 1. Competitor Types, Priority & Lifecycle
- **Types:** `direct`, `indirect`, `aspirational`, `emerging`, `substitute`.
- **Priority:** `high`, `medium`, `low`.
- **Tracking Statuses:** `pending_review` (private custom competitor), `configured` (linked to approved canonical brand), `paused`, `archived`. *(None of these statuses imply live scraping jobs are running in Milestone 03.)*

## 2. Safeguards & Workspace Limits
- **Own-Brand Protection:** Attempting to add an organization's own brand (by `brand_id` or normalized name) as a competitor is rejected with `409 Conflict`.
- **Duplicate Prevention:** Unique active `(organization_id, brand_id, organization_market_id)` enforced at both service and PostgreSQL partial-index level (`uq_competitors_active_brand_market`).
- **Configurable Limits:** `MAX_ACTIVE_COMPETITORS_PER_WORKSPACE` (default `10`), `MAX_OWN_BRANDS_PER_WORKSPACE` (`3`), `MAX_ACTIVE_MARKETS_PER_WORKSPACE` (`5`). Archived records do not consume active capacity.
- **Tenant Isolation:** Private notes, priorities, and competitor records are protected by both `TenantContext` and PostgreSQL `ENABLE` + `FORCE ROW LEVEL SECURITY`.
