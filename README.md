# NichePulse — AI-Powered Business Intelligence Platform

NichePulse is a multi-tenant AI Business Intelligence SaaS platform that monitors approved competitor sources, preserves append-only historical observations, analyzes verified evidence with Google Gemini, and delivers personalized weekly intelligence reports.

The initial vertical targets independent **US Skincare and Beauty DTC** brands.

> **Current Status:** Milestone 01 (Project Foundation) & Milestone 02 (Authentication, Authorization & Multi-Tenancy) implemented. Business intelligence modules (competitors, collection, Gemini analysis, reports, billing) belong to Milestones 03–08.

---

## Implemented Capabilities (Milestones 01–02)

- **Foundation:** Modular FastAPI monolith, Pydantic v2 settings, structured JSON logging, Request ID tracing, Docker Compose (`api`, `web`, `postgres`, `redis`, `mailpit`).
- **Authentication & Sessions:** Argon2id password hashing (15+ char passphrases), short-lived JWT access cookies (`HttpOnly`), rotating opaque refresh tokens with family replay detection, email verification, password reset & change, session list & revocation.
- **Multi-Tenancy & RBAC:** Multi-organization workspaces, server-verified tenant context, centralized 12-permission RBAC matrix (`owner`, `admin`, `reviewer`, `member`) with anti-escalation rules, team invitations, workspace switching, and transactional ownership transfer.
- **Defense in Depth:** PostgreSQL Row-Level Security (`ENABLE` + `FORCE`) with restricted non-superuser `nichepulse_app` role, double-submit CSRF + Origin validation, security headers, Redis rate limiting, and sanitized audit logs.
- **Frontend (JavaScript Only):** Next.js 15 App Router + Tailwind CSS auth flows, workspace onboarding, protected dashboard, workspace switcher, and profile/workspace/team/security settings.

---

## Quick Start (Windows PowerShell)

```powershell
# 1. Start infrastructure (Docker Desktop must be running)
docker compose up -d --build

# 2. Provision restricted RLS role (one-time on existing DB) & run migrations
docker compose exec -T api alembic upgrade head

# 3. Run backend tests & linters
cd apps\api
.\.venv\Scripts\pytest.exe
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\black.exe --check app tests
```

### Local URLs
- **Frontend:** http://localhost:3000
- **API Docs (Swagger):** http://localhost:8000/docs
- **Health / Readiness:** http://localhost:8000/api/v1/health & `/health/ready`
- **Mailpit Dev Email Inbox:** http://localhost:8025

---

## Documentation
- [System Architecture](docs/system-architecture.md)
- [Authentication Architecture](docs/authentication-architecture.md)
- [Multi-Tenancy Architecture](docs/multi-tenancy-architecture.md)
- [Roles & Permissions](docs/roles-and-permissions.md)
- [Authentication & Multi-Tenancy API](docs/authentication-api.md)
- [Database Security & PostgreSQL RLS](docs/database-security.md)
- [Development Setup](docs/development-setup.md)
- [Environment Variables](docs/environment-variables.md)
- [Milestone 01 Report](docs/milestone-01-report.md)
- [Milestone 02 Report](docs/milestone-02-report.md)
