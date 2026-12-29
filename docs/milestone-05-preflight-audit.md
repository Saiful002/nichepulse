# SignalIntel — Milestone 05 Preflight Audit & Data Availability Plan (M05.01)

## 1. Existing Foundation Verified (Milestones 01–04)

| Milestone | Verified Capabilities | Reused by Milestone 05 |
| --- | --- | --- |
| **M01–M02** | FastAPI monolith, PostgreSQL 16 + dual-role RLS (`nichepulse_app`), Redis 7, Auth, RBAC (`intelligence.read`, `intelligence.review`), Audit logs. | `set_tenant_context()`, `require_header_permission`, `record_audit_event()`. |
| **M03 + M03E** | Business profiles, Industries, Global Brands, Markets, Competitors (`manual` & `ai_discovery`), `DataSource`, `SourcePolicy`, `SourceSubscription`, `GeminiService` (`google-genai`), `AIUsageLog`. | `GeminiService.generate_structured()`, `AIUsageLog`, `BusinessProfile`, `OrganizationMarket`, `Competitor`. |
| **M04** | `collection_jobs`, `raw_observations`, `normalized_products`, `product_variants`, `product_snapshots`, `price_snapshots`, `detected_changes`, `change_intelligence_records`, live Paula's Choice & CeraVe data verified. | Primary evidence source for Market Trends, Pricing, Product Launches, Product Opportunities, Competitor Strategy & Strategic Recommendations. |
| **Baseline Tests** | **56 passed, 0 failed** (including real PostgreSQL RLS across M02, M03, M03E & M04). | Full regression suite re-run after M05. |

---

## 2. Honest Data Coverage & Missing Ingestion Disclosure

- **Available from Milestone 04:** Authorized competitor product/service catalogs, Schema.org structured metadata, Decimal `PriceSnapshot` history, `ProductSnapshot` history, `DetectedChange` events (`product_discovered`, `price_increased`, `price_decreased`, `discount_started`, `availability_changed`, etc.), and immutable `RawObservation` records.
- **Data-Limited Categories Until Dedicated Authorized Adapters Are Added:**
  - **Customer Sentiment & Complaints:** Requires authorized review observations (`resource_type='review'` or `source_type='public_review_platform'`). When sample size `< INTELLIGENCE_MIN_REVIEW_SAMPLE_SIZE` (default `10`), the analyzer honestly reports `insufficient_evidence` / data-limited status instead of fabricating customer quotes or percentages.
  - **Advertising Intelligence:** Requires authorized `public_advertising_library` observations. When absent, reports data-limited status and never infers ad spend, impressions, or ROAS.
  - **Supplier Intelligence:** Requires authorized `supplier_directory` observations. When absent, reports data-limited status and never fabricates manufacturers or contacts.

---

## 3. New Database Tables (Incremental Migrations `0011` & `0012`)
All 7 new tables are tenant-owned (`organization_id`) with `ENABLE` + `FORCE ROW LEVEL SECURITY` under `nichepulse_app`:
1. `intelligence_runs`
2. `intelligence_insights` (with `insight_fingerprint` deduplication & `version` history)
3. `insight_evidence`
4. `market_trends`
5. `sentiment_analyses`
6. `product_opportunities`
7. `strategic_recommendations`
