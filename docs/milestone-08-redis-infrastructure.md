# Milestone 08 — Redis & Cache Infrastructure (`M08.07`)

> **Status:** Centralized `RedisCacheService` implemented; Upstash Redis provisioning `Requires external configuration` & owner approval.

---

## 1. Managed Redis Selection
- **Recommended Provider:** **Upstash Redis via Vercel Marketplace** (region `us-east-1` matching `iad1`).
- **Protocol:** `rediss://` TLS connection URL (already validated in `Settings.validate_redis_url`).
- **Environments:** Separate Redis databases/tokens for Local (Docker Redis 7), Preview (Upstash Preview), and Production (Upstash Production).

---

## 2. Responsibilities & Authoritative Boundaries
- **Used For:** Auth rate limiting, short-lived entitlement cache (`60s` TTL), distributed schedule deduplication locks (`NX + EX`), and Docker-mode worker queues.
- **Never Authoritative For:** Subscription status, payments, invoices, or business intelligence records (PostgreSQL is always the single source of truth).

---

## 3. Resilience & Fail-Safe Policy (`apps/api/app/services/redis_cache_service.py`)
- **Key Namespacing:** `{REDIS_KEY_PREFIX}:{APP_ENV}:{namespace}:{id}` (prevents cross-environment key collisions).
- **Bounded Timeouts:** `REDIS_SOCKET_TIMEOUT_SECONDS=3.0` for both connect and read/write, with `retry_on_timeout=True`.
- **Fail-Safe Degradation:**
  - Cache reads/writes (`get_json`/`set_json`) log a warning and fall back cleanly to PostgreSQL if Redis is temporarily unreachable.
  - Distributed schedule locks (`acquire_lock`) return `False` on error to avoid duplicate storms.
  - Authentication rate limiting honors `RATE_LIMIT_FAIL_CLOSED_IN_PROD=true` in production to prevent brute-force bypasses during outages.
