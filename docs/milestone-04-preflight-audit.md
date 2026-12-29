# SignalIntel — Milestone 04 Preflight Audit & Integration Plan (M04.01 & M04.02)

## 1. Existing System Inventory (Milestones 01–03 + M03 Extension + SignalIntel Rebrand)

| Layer | Verified Existing State | Reused by Milestone 04 |
| --- | --- | --- |
| **Brand & Identity** | Official brand **SignalIntel** across FastAPI, Next.js (JavaScript only, `0` TS files), Docker (`signalintel-*`), and GitHub (`Saiful002/signalintel`). | All new M04 UI, APIs, worker logs, and docs use `SignalIntel`. |
| **Database & RLS** | PostgreSQL 16 at revision `0008_m03e_rls_and_grants`; dual-role RLS (`nichepulse_user` migrations vs `nichepulse_app` runtime). | Incremental migrations `0009_m04_data_collection` & `0010_m04_rls_and_grants`; `set_tenant_context()`, `app_current_org_id()`. |
| **Source Governance (M03)** | `DataSource`, versioned `SourcePolicy`, `SourceSubscription`, `ReviewRequest`, and fail-closed `source_service.evaluate_source_eligibility()`. | Reused directly before every manual and scheduled collection run; new source registrations still require governance approval. |
| **Competitors & Monitoring (M03 + M03E)** | `Competitor` (both `manual` and `ai_discovery`), `MonitoringPreference`, `CompetitorMonitoringOverride`, `OrganizationMarket`. | Both manual and AI-discovered competitors use the exact same collection pipeline and monitoring frequencies. |
| **SSRF & Retrieval (M03E)** | `website_retrieval_service.validate_url_for_ssrf()` (HTTP/HTTPS, ports 80/443, DNS IP validation, private/loopback/metadata blocking). | Reused and extended with conditional HTTP (`ETag`/`Last-Modified`), per-domain rate limiting, sitemap parsing, and structured-data/ecommerce adapters. |
| **Gemini AI (M03E)** | `GeminiService` (`google-genai`, single `GEMINI_MODEL`, `AIUsageLog`, prompt-injection delimiters). | Reused strictly AFTER deterministic extraction, normalization, hashing, and change detection; skipped on unchanged hashes. |
| **Background Workers** | Durable Redis reliable-queue worker (`BRPOPLPUSH`, stale-job recovery, RLS context, graceful shutdown). | Extended with `collection_worker.py` (`signalintel:collection:queue`) and `collection_scheduler.py` (`signalintel-collection-worker` & `signalintel-collection-scheduler` Docker services). |
| **Baseline Tests** | **49 passed, 0 failed** (including real PostgreSQL RLS tests). | Full regression suite re-run after M04 implementation. |

---

## 2. Technical Integration Strategy (M04.02)

1. **Reused Tables (No Duplication):** `organizations`, `users`, `competitors`, `organization_markets`, `data_sources`, `source_policies`, `source_subscriptions`, `monitoring_preferences`, `competitor_monitoring_overrides`, `review_requests`, `audit_logs`, `ai_usage_logs`.
2. **New Tenant-Owned Tables (8 Tables, All RLS-Protected):**
   - `collection_jobs`: Durable manual/scheduled job state, stages, page/observation/change counters, retries, error codes, and partial unique active-job constraint.
   - `raw_observations`: Immutable HTTP retrieval evidence (`resource_url`, `http_status`, `etag`, `last_modified`, `content_hash`, bounded raw excerpt, `extraction_status`).
   - `normalized_products`: Unified product & service entity (`entity_type`: `product` | `service`), canonical URL, normalized name, category, SKU, availability, `consecutive_missing_runs`, `data_quality_status`.
   - `product_variants`: Stable variant records linked to `normalized_products` (Decimal price, currency, SKU, attributes).
   - `product_snapshots`: Append-only historical snapshots created only when content/metadata changes.
   - `price_snapshots`: Append-only Decimal (`Numeric(12, 2)`) price history preserving currency separation.
   - `detected_changes`: Deterministic change events with unique `(organization_id, event_fingerprint)` deduplication constraint.
   - `change_intelligence_records`: Gemini semantic interpretations strictly linked to stored `detected_change_id` and `supporting_observation_ids_json`.
3. **Zero New Paid Infrastructure:** Uses existing PostgreSQL 16, Redis 7, HTTPX, BeautifulSoup4, and `google-genai`.
