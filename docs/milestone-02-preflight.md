# SignalIntel — Milestone 02 Preflight Audit

**Date:** 2026-12-28  
**Scope:** Pre-implementation verification of Milestone 01 before building Milestone 02 (Authentication, Authorization & Multi-Tenancy).

---

## 1. Existing Project Status
- **Repository Root:** `D:\nichepulse`
- **Git Status:** Clean working tree on branch `main` (Milestone 01 committed).
- **Backend Runtime:** Python `3.15.2` inside `apps/api/.venv`, FastAPI `0.168.5`, SQLAlchemy `2.1.10`, Alembic `1.20.1`, Psycopg `3.3.11`, Redis `5.3.1`, Pytest `8.4.2`, Ruff `0.17.8`, Black `25.12.0`.
- **Frontend Runtime:** Next.js `15.5.31`, React `19.x`, Tailwind CSS `3.4.17` (**JavaScript only** — zero `.ts`/`.tsx` files, no `tsconfig.json`).
- **Docker:** Docker Desktop `29.10.2` / Docker Compose `v5.8.1` (WSL 2 Linux engine).

---

## 2. Milestone 01 Verification Results
- **Pytest Suite (`apps/api/tests/test_health.py`):** `9 passed, 0 failed, 0 skipped` (2.91s).
- **Alembic Baseline:** `0001_initial_baseline` present and untouched; future migrations will build incrementally on top of it.
- **Docker Compose Services:** Docker Desktop was stopped on boot and restarted during preflight; existing persistent volumes (`nichepulse_postgres_data`, `nichepulse_redis_data`) are preserved.

---

## 3. Existing Files to Be Reused
- `apps/api/app/core/config.py` — extend `Settings` with JWT, cookie, email, rate-limiting, workspace limits, and dual DB URLs (`DATABASE_URL` + `MIGRATION_DATABASE_URL`).
- `apps/api/app/core/logging.py` — reuse structured JSON logging and `request_id_ctx` (strictly excluding tokens/passwords).
- `apps/api/app/core/exceptions.py` — extend with `UnauthorizedException` (401), `ForbiddenException` (403), `ConflictException` (409), and `TooManyRequestsException` (429).
- `apps/api/app/db/base.py` & `apps/api/app/db/session.py` — reuse `Base` metadata and SQLAlchemy 2.x session factory; add transaction-local PostgreSQL RLS tenant context helpers.
- `apps/api/app/middleware/request_id.py` — reuse and pair with `SecurityHeadersMiddleware`.
- `apps/api/app/api/v1/endpoints/health.py` — preserve untouched.
- `apps/web/app/globals.css`, `apps/web/tailwind.config.js`, `apps/web/components/TopNav.jsx` — extend existing B2B SaaS design system.

---

## 4. Required New Dependencies
### Backend (`apps/api`)
- `argon2-cffi` — maintained Argon2id password hashing & rehashing.
- `PyJWT` — explicit-algorithm JWT signing & verification (already pulled transitively by `redis`, now explicitly declared).
- `email-validator` — Pydantic `EmailStr` validation.
- *(Email delivery uses stdlib `smtplib` for Mailpit in development and `httpx` for Resend API in production; rate limiting uses existing `redis`.)*

### Infrastructure (`docker-compose.yml`)
- `axllent/mailpit` (development email capture on `127.0.0.1:1025` SMTP and `127.0.0.1:8025` Web UI/API).
- Restricted non-superuser PostgreSQL runtime role (`nichepulse_app`, `NOBYPASSRLS`) separate from migration owner role (`nichepulse_user`).

---

## 5. Proposed Implementation Sequence
1. **Phase A:** Preflight audit & install security dependencies.
2. **Phase B:** Identity & security SQLAlchemy models + incremental Alembic migrations + PostgreSQL roles & RLS policies.
3. **Phase C:** Password service, JWT/opaque refresh token service, email service, and full auth endpoints.
4. **Phase D:** Organizations, tenant context dependency, RBAC permission matrix, PostgreSQL RLS enforcement, and workspace switching.
5. **Phase E:** Invitations, team membership management, and transactional ownership transfer.
6. **Phase F:** Security headers, CSRF protection, Redis rate limiting, and audit logging.
7. **Phase G:** Next.js JavaScript-only auth pages, onboarding, protected dashboard, and settings pages.
8. **Phase H:** Unit, integration, real PostgreSQL RLS, security regression, frontend E2E, and M01 regression tests.
9. **Phase I:** Architecture, security, API, and Milestone 02 final reports.

---

## 6. Security Assumptions
- All secrets (`JWT_SECRET_KEY`, DB credentials) come strictly from environment variables; placeholder secrets are rejected in `production`.
- Access & refresh tokens are stored exclusively in `HttpOnly` cookies (never `localStorage` or `sessionStorage`).
- State-changing cookie-authenticated requests require CSRF validation (`X-CSRF-Token` double-submit cookie + `Origin` validation).
- Next.js rewrites `/api/*` to the backend API so browser requests operate same-origin in local development and production.
- PostgreSQL RLS is enforced via a restricted runtime role (`nichepulse_app`, `NOBYPASSRLS`, non-owner) with transaction-local `SET LOCAL app.current_organization_id` and `SECURITY DEFINER` bootstrap helpers with fixed `search_path`.
