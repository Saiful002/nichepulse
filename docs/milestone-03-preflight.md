# SignalIntel — Milestone 03 Preflight Audit

**Date:** 2026-12-28  
**Scope:** Pre-implementation verification of Milestones 01 & 02 before building Milestone 03 (Industry, Brand, Competitor & Data Source Management).

---

## 1. Existing Project Status
- **Docker Compose Stack:** All 5 containers (`postgres`, `redis`, `mailpit`, `api`, `web`) are `Up (healthy)`.
- **Live Readiness:** `GET http://localhost:3000/api/v1/health/ready` -> `200 OK` (`postgres: healthy`, `redis: healthy`).
- **Alembic Head:** `0004_oauth_accounts` (`0001_initial_baseline` -> `0002_identity_and_security` -> `0003_postgresql_rls` -> `0004_oauth_accounts`).
- **Automated Tests:** All 27 Milestone 01 & 02 tests (including Google/GitHub OAuth and live PostgreSQL RLS under `nichepulse_app`) passing.

---

## 2. Global Reference vs. Tenant-Owned Data Classification (`M03.02`)

| Table | Scope | Read Access | Write Access | RLS Enforced |
| --- | --- | --- | --- | :---: |
| `industries` | Global Reference | Authenticated users (active only) | Platform Admin (`industries.manage`) | No |
| `brands` | Global Reference | Authenticated users (`approved` only) | Platform Admin (`global_brands.manage`) | No |
| `brand_industries` | Global Reference | Authenticated users | Platform Admin (`global_brands.manage`) | No |
| `brand_aliases` | Global Reference | Authenticated users (for approved brands) | Platform Admin (`global_brands.manage`) | No |
| `brand_domains` | Global Reference | Authenticated users (for approved brands) | Platform Admin (`global_brands.manage`) | No |
| `intelligence_categories` | Global Reference | Authenticated users (active only) | Platform Admin / Seed | No |
| `data_sources` | Global Reference | Authenticated users (approved/active) | Platform Admin (`global_sources.manage`) | No |
| `source_policies` | Global Reference | Customer-safe summary fields only | Platform Admin (`source_policies.review`) | No |
| `business_profiles` | **Tenant-Owned** | Active org members (`business_profile.read`) | Owner / Admin (`business_profile.update`) | **Yes (`ENABLE` + `FORCE`)** |
| `organization_brands` | **Tenant-Owned** | Active org members (`organization_brands.read`) | Owner / Admin (`organization_brands.manage`) | **Yes (`ENABLE` + `FORCE`)** |
| `organization_markets` | **Tenant-Owned** | Active org members (`markets.read`) | Owner / Admin (`markets.manage`) | **Yes (`ENABLE` + `FORCE`)** |
| `competitors` | **Tenant-Owned** | Active org members (`competitors.read`) | Owner / Admin (`competitors.*`) | **Yes (`ENABLE` + `FORCE`)** |
| `monitoring_preferences` | **Tenant-Owned** | Active org members (`monitoring.read`) | Owner / Admin (`monitoring.update`) | **Yes (`ENABLE` + `FORCE`)** |
| `competitor_monitoring_overrides` | **Tenant-Owned** | Active org members (`monitoring.read`) | Owner / Admin (`monitoring.update`) | **Yes (`ENABLE` + `FORCE`)** |
| `source_subscriptions` | **Tenant-Owned** | Active org members (`sources.read`) | Owner / Admin (`sources.configure`) | **Yes (`ENABLE` + `FORCE`)** |
| `review_requests` | **Tenant-Owned** *(Admin review via SECURITY DEFINER queue)* | Owning org (`sources.read`) / Platform Admin (`review_requests.manage`) | Owning org (`sources.request`) / Platform Admin | **Yes (`ENABLE` + `FORCE`)** |
| `onboarding_progress` | **Tenant-Owned** | Active org members (`onboarding.read`) | Owner / Admin (`onboarding.manage`) | **Yes (`ENABLE` + `FORCE`)** |

---

## 3. Security & Non-Scope Guardrails
- No live web scraping, outbound HTTP fetching to user-submitted URLs, Gemini API calls, scheduled collection jobs, or billing/subscriptions are implemented in Milestone 03.
- Unknown, expired, restricted, or prohibited source policies **fail closed** (`eligible: false`).
- Platform admin permissions (`super_admin`) are strictly separated from workspace roles (`owner`, `admin`, `reviewer`, `member`) and never grant unrestricted direct access to private tenant data.
