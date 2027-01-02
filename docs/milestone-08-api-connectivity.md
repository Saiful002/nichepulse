# Milestone 08 — Frontend & Backend API Connectivity (`M08.05`)

> **Status:** Completed and verified locally (`api-client.js` + `next.config.js` + CORS/CSRF middleware).

---

## 1. Communication Flow (Same-Origin Rewrite Recommended)

```mermaid
sequenceDiagram
  participant B as Browser (www.signalintel.com)
  participant W as Next.js on Vercel (apps/web)
  participant A as FastAPI on Vercel (apps/api)

  B->>W: POST /api/v1/competitors (HttpOnly Cookies + X-CSRF-Token + X-Organization-ID)
  W->>A: Proxied HTTPS request to INTERNAL_API_URL/api/v1/competitors
  A->>A: RequestIDMiddleware -> SecurityHeadersAndCSRFMiddleware -> JWT + Tenant RLS
  A-->>W: 200 JSON + X-Request-ID
  W-->>B: 200 JSON + X-Request-ID
```

---

## 2. Cookie & CSRF Policy
- **Tokens:** Short-lived JWT access token (`15m`) + opaque rotating refresh token (`14d`) stored exclusively in `HttpOnly` cookies (never `localStorage`/`sessionStorage`).
- **Production Attributes:** `HttpOnly=true`, `Secure=true` (enforced by `config.py`), `SameSite=Lax` (for same-origin `/api/*` rewrite) or `SameSite=None` + `AUTH_COOKIE_DOMAIN=.signalintel.com` (if calling `api.signalintel.com` directly from `www.signalintel.com`).
- **CSRF Protection:** Double-submit cookie (`np_csrf_token` + `X-CSRF-Token` header) + `Origin`/`Referer` allowlist (`ALLOWED_ORIGINS`). Wildcard `*` is strictly rejected in production.
- **Exempt Machine-to-Machine Paths:** Only `/api/v1/billing/webhooks/*` (HMAC-verified) and `/api/v1/internal/*` (constant-time `CRON_SECRET` / `INTERNAL_JOB_SECRET`) bypass browser cookie CSRF.

---

## 3. Client Reliability (`apps/web/lib/api-client.js`)
- Centralized `apiFetch()` and `apiFetchRaw()` (for PDF blob downloads).
- `30,000ms` default `AbortController` timeout with normalized `ApiError(code="request_timeout")`.
- Automatic single-flight `POST /api/v1/auth/refresh` on `401 Unauthorized`.
- Automatic single retry for idempotent `GET` requests on network failure or `502`/`503`/`504`.
- Propagates `X-Request-ID` into every `ApiError` for support debugging.
