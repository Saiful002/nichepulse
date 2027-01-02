# Milestone 08 — Application Security Audit (`M08.12`)

> **Status:** Completed and verified locally (`0` exposed secrets in tracked files, `0` TypeScript files, `85` backend tests including security regression & RLS suites).

---

## 1. Security Verification Matrix

| Security Domain | Controls Verified | Status |
|---|---|---|
| **Authentication** | Argon2id password hashing, 15m HS256 JWT in `HttpOnly` cookies, rotating opaque refresh tokens, email verification, Google/GitHub OAuth, Redis login/register/reset rate limiting (`RATE_LIMIT_FAIL_CLOSED_IN_PROD=true`). | Completed and verified |
| **Authorization & Multi-Tenancy** | Server-side `TenantContext` verification, RBAC (`owner`, `admin`, `analyst`, `viewer`), PostgreSQL `ENABLE` + `FORCE ROW LEVEL SECURITY` on all M02–M07 tenant tables under `nichepulse_app`. | Completed and verified |
| **CSRF & Headers** | Double-submit `np_csrf_token` + `X-CSRF-Token`, strict `Origin`/`Referer` allowlist, `nosniff`, `DENY`, `HSTS` in prod, `Cache-Control: no-store` on auth/billing routes. | Completed and verified |
| **Webhook Security** | HMAC-SHA256 signature verification (`Paddle-Signature`, `Stripe-Signature`, `X-Mock-Signature`), idempotent `webhook_events` deduplication, replay protection. | Completed and verified |
| **Internal Cron/Jobs** | Constant-time `CRON_SECRET` / `INTERNAL_JOB_SECRET` verification (`403` when unset, `401` when invalid). | Completed and verified |
| **SSRF & Source Governance** | `url_safety.py` blocks localhost, RFC1918 private IPs, link-local/cloud metadata (`169.254.169.254`), non-HTTP(S) schemes, oversized responses, and unapproved sources; robots.txt respected. | Completed and verified |
| **Secret Hygiene** | `git grep` secret scan on tracked files returned **0 matches**; `redact_secrets()` strips `Bearer`, `AIza`, `pdl_`, `sk_`, `whsec_`, `re_` from logs. `.env` is gitignored. | Completed and verified |
| **File Storage** | Tenant-prefixed keys, MIME & size checks, path-traversal blocking, private Vercel Blob required on Vercel prod. | Completed and verified |

---

## 2. Dependency Inventory & Hygiene
- **Python (`apps/api/requirements.txt`):** 20 pinned-range dependencies; zero unused AI providers, zero Celery/broker bloat.
- **JavaScript (`apps/web/package.json`):** Next.js `15.1.0`, React `19.0.0`, Tailwind `3.4.17`, `lucide-react` `0.468.0`.
- **Recommendation for Production CI:** Enable GitHub Dependabot alerts and `pip-audit` / `npm audit --audit-level=high` as scheduled weekly CI checks.
