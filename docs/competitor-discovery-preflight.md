# Milestone 03 Extension — AI Competitor Discovery Preflight Audit (M03E.01)

## 1. Existing System Status (Milestones 01–03)

| Layer | Current State | Reusable Components |
| --- | --- | --- |
| **Database & Migrations** | PostgreSQL 16 (`0006_m03_rls_and_grants` at head), dual-role RLS (`nichepulse_user` migration owner, `nichepulse_app` restricted runtime role). | `Base`, `SessionLocal`, `set_tenant_context()`, `app_current_org_id()`, `app_current_user_id()`. |
| **Business Configuration** | 17 M03 tables implemented (`industries`, `brands`, `brand_aliases`, `brand_domains`, `business_profiles`, `organization_brands`, `organization_markets`, `competitors`, `data_sources`, `source_policies`, `source_subscriptions`, `monitoring_preferences`, `review_requests`, `onboarding_progress`). | `brand_service.normalize_brand_name`, `brand_service.find_duplicate_candidates`, `competitor_service`, `url_normalization.normalize_website_url`, `SHARED_MARKETPLACE_DOMAINS`, `audit_service.record_audit_event`. |
| **Auth, RBAC & Multi-Tenancy** | 29 workspace permissions + 5 `PlatformPermission` values; Argon2id, JWT access cookies, rotating opaque refresh tokens, Google & GitHub OAuth, double-submit CSRF. | `require_header_permission(Permission.COMPETITORS_CREATE/READ/UPDATE)`, `require_platform_permission`, `TenantContext`. |
| **Redis & Workers** | Redis 7 (`appendonly yes`) running for rate limiting & readiness checks. No durable background worker yet. | `REDIS_URL`, `redis` Python client. |
| **Frontend (JS Only)** | Next.js 15 App Router, React 19, Tailwind CSS, Lucide icons, `0` TypeScript files (`27/27` routes building cleanly). | `apps/web/app/dashboard/competitors/page.js`, `apps/web/app/dashboard/competitors/[id]/page.js`, `apiFetch`, `useWorkspace`, `PERMISSIONS`. |
| **AI Provider (Gemini)** | No Gemini integration implemented yet (deferred from M03). | Ready to add official `google-genai` SDK with single configurable `GEMINI_MODEL`. |

---

## 2. Architectural Constraints & Security Assumptions

1. **Strict Competitor Limits:**
   - `MAX_ACTIVE_COMPETITORS_PER_WORKSPACE=10` (manual + AI combined).
   - `MAX_AI_DISCOVERED_COMPETITORS_PER_WORKSPACE=5` (AI-discovered only).
   - Enforced atomically via workspace-level row lock (`SELECT ... FOR UPDATE` on `organizations` row in PostgreSQL) across manual create, AI auto-add, and archive restore.
   - `addition_method` (`manual` | `ai_discovery`) is immutable through standard competitor PATCH endpoints.
2. **Defense-in-Depth Tenant Isolation:**
   - All 5 new tenant-owned tables (`business_website_analyses`, `competitor_discovery_jobs`, `competitor_discovery_candidates`, `competitor_discovery_evidence`, `ai_usage_logs`) will enable `ENABLE` + `FORCE ROW LEVEL SECURITY` using `app_current_org_id()`.
   - Background worker must explicitly call `set_tenant_context(db, organization_id=..., user_id=...)` inside each transaction and revalidate user membership & permissions before persisting discovered competitors.
3. **SSRF & Prompt Injection Hardening:**
   - Website retrieval validates scheme (HTTP/HTTPS), ports (80/443), DNS resolution (blocking private/loopback/link-local/reserved/metadata IPs), and every redirect hop (`<= 3`), with `<= 8` same-site pages, `<= 15s/page`, `<= 2 MB/response`, and `robots.txt` check.
   - Untrusted HTML/search text is strictly delimited from system prompts; Gemini never writes to DB, never approves global brands, and never controls final deterministic ranking or thresholds.
4. **Source Governance & No Fabrication:**
   - AI-discovered competitor websites are NOT automatically approved as M03 `DataSource` / `SourcePolicy` records.
   - Unknown fields remain `null` / `"unknown"`; zero fabricated URLs, token counts, or revenue/traffic stats.
   - Grounded search unavailability fails safely rather than silently substituting ungrounded guesses.
5. **Durable Background Worker:**
   - Minimal durable Redis-backed worker (`apps/api/app/workers/discovery_worker.py`) using Redis reliable queue (`BRPOPLPUSH` / processing list + stale-job recovery + graceful shutdown + PostgreSQL status persistence) running as a dedicated `worker` service in `docker-compose.yml`. Works identically on Linux Docker and Windows local dev without `os.fork()` limitations.

---

## 3. New Dependencies Required

- `google-genai` (official Google Gen AI Python SDK for Gemini & Google Search grounding).
- `beautifulsoup4` (HTML content extraction and noise stripping).
- No TypeScript dependencies, no OpenAI/Anthropic SDKs.

---

## 4. Proposed Implementation Sequence

1. **Phase A (M03E.01–M03E.08):** Preflight audit, install `google-genai` & `beautifulsoup4`, extend `Competitor` model, create 5 new discovery/usage models, create migrations `0007_m03e_competitor_discovery` and `0008_m03e_rls_and_grants`, verify upgrade/downgrade on live PostgreSQL.
2. **Phase B (M03E.09–M03E.16, M03E.51–M03E.58):** Config settings, central `GeminiService` with grounding & usage tracking, SSRF-safe `WebsiteRetrievalService`, `BusinessAnalysisService` with tenant-isolated cache, versioned prompts & Pydantic schemas.
3. **Phase C & D (M03E.17–M03E.30):** Market-aware search query generation, grounded research, identity & evidence validation, market filtering, deterministic 6-dimension relevance scoring (0–100, threshold 75), duplicate detection, transactional capacity-locked auto-add.
4. **Phase E (M03E.31–M03E.41):** Durable Redis worker, `docker-compose.yml` worker service, concurrency/idempotency/cancellation controls, and all 8 discovery & diagnostics API endpoints.
5. **Phase F (M03E.42–M03E.50):** Next.js JavaScript-only UI extensions on `/dashboard/competitors` and `/dashboard/competitors/[id]` (Discover with AI modal, capacity bar, live progress polling, results, history, relevance breakdown).
6. **Phase H & I (M03E.62–M03E.75):** Unit, integration, security/SSRF/RLS tests, full regression suite, architecture/API/completion docs, and live Docker Compose stack verification.
