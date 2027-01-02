# Milestone 08 — Application Performance & Baseline (`M08.17`)

> **Status:** Local baseline measured and verified; cloud production load test `Requires external configuration` (after Preview deployment).

---

## 1. Measured Local Baseline (2027-01-02)
- **Backend Health Endpoint (`GET /api/v1/health`, 20 sequential requests against live Docker API):**
  - `p50`: **16.08 ms**
  - `p95`: **18.93 ms** (target: `< 500 ms` — well within target)
  - `max`: **96.71 ms**
- **Frontend Production Build (`npm run build` on Next.js 15.5.31):**
  - Compile time: **6.6 s**
  - Static routes prerendered: **32/35** (`First Load JS shared by all: 103 kB`; largest route `/dashboard/competitors` = `117 kB`)
  - Dynamic SSR routes: **3/35** (`collection/jobs/[id]`, `collection/products/[id]`, `competitors/[id]`, `data-sources/[id]`, `intelligence/insights/[id]`, `reports/[id]`)

---

## 2. Production Optimizations Implemented
- **Serverless DB Connection Discipline:** `DB_USE_NULL_POOL=true` + `statement_timeout=30000ms` prevent connection saturation and slow-query pileups.
- **Entitlement Caching:** 60-second Redis cache (`BILLING_ENTITLEMENT_CACHE_TTL_SECONDS=60`) reduces repeated DB reads on hot workspace endpoints.
- **Bounded Pagination:** `DEFAULT_PAGE_SIZE=20`, `MAX_PAGE_SIZE=100` enforced across list APIs.
- **Client Timeout & Safe GET Retry:** 30s `AbortController` timeout + single retry on 502/503/504 in `api-client.js`.
- **Database Indexes:** Composite indexes on `(organization_id, created_at)`, `(organization_id, status)`, and unique keys across M02–M07 migrations (`0001`–`0016`).
