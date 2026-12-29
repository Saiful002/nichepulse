# SignalIntel — AI-Powered Business Intelligence Platform

> *"Turn Market Signals Into Business Intelligence."*

SignalIntel helps businesses discover competitors, understand market movements, analyze competitive intelligence, and identify growth opportunities through AI-powered research powered by Google Gemini.

*(Previously branded as NichePulse.)*

> **Current Status:** Milestone 01 (Foundation), Milestone 02 (Auth, Multi-Tenancy, RLS + OAuth), Milestone 03 (Business Config, Brands, Competitors & Source Governance), Milestone 03 Extension (AI Competitor Discovery with Google Gemini), and **Milestone 04 (Data Collection & Change Intelligence Engine)** implemented. Weekly report generation and subscription billing belong to Milestones 05–08.

---

## Implemented Capabilities (Milestones 01–03 + M03 Extension)

- **Foundation (M01):** Modular FastAPI monolith, Pydantic v2 settings, structured JSON logging, Request ID tracing, Docker Compose (`api`, `worker`, `web`, `postgres`, `redis`, `mailpit`).
- **Authentication & Sessions (M02 + OAuth):** Argon2id password hashing (15+ char passphrases), short-lived JWT access cookies (`HttpOnly`), rotating opaque refresh tokens with family replay detection, Google & GitHub OAuth 2.0, email verification, password reset & change, session list & revocation.
- **Multi-Tenancy & RBAC (M02–M03):** Multi-organization workspaces, server-verified tenant context, centralized 29-permission workspace RBAC matrix (`owner`, `admin`, `reviewer`, `member`) + 5 separate platform-admin permissions (`super_admin`), team invitations, workspace switching, and transactional ownership transfer.
- **Business Configuration & Governance (M03):** Hierarchical Industry taxonomy, shared canonical Global Brand Directory with duplicate detection & transactional merge, workspace Business Profiles & Own Brands, Multi-Market configs, Competitor tracking with private notes & workspace limits, Governance-gated Data Sources & versioned fail-closed Source Policies, Monitoring Preferences & per-competitor overrides, Review Request queue, server-derived Onboarding Progress, and versioned `CollectionConfigurationContract` for Milestone 04.
- **AI Competitor Discovery Engine (M03 Extension):** Google Gemini (`google-genai` SDK) + Google Search grounding, SSRF-hardened bounded website analyzer with 168h tenant-isolated cache, deterministic 6-dimension relevance scoring (0–100, threshold 75) & evidence quality gate, strict transactional competitor capacity limits (`<= 10` total, `<= 5` AI-discovered), durable Redis-backed background worker, and full Next.js discovery modal, progress tracker, results, and relevance breakdown UI.
- **Data Collection & Change Intelligence Engine (M04):** Governance-enforced manual & scheduled data collection (`collection-worker` + `collection-scheduler`), modular adapters (`WebsiteAdapter`, `SitemapAdapter`, `StructuredDataAdapter`, `EcommerceAdapter`), conditional HTTP (`ETag`/`Last-Modified`), immutable `RawObservation`, unified product/service normalization & `Decimal` price history, deterministic SHA-256 hashing & deduplicated 11-event change detection, Gemini change interpretation (skipped on unchanged content), and `/dashboard/collection` UI with SVG price history charts.
- **Defense in Depth:** PostgreSQL Row-Level Security (`ENABLE` + `FORCE`) across all tenant-owned tables with restricted non-superuser `nichepulse_app` role, double-submit CSRF + Origin validation, security headers, Redis rate limiting, SSRF-safe URL normalization, and sanitized audit logs.
- **Frontend (JavaScript Only):** Next.js 15 App Router + Tailwind CSS auth flows, business onboarding wizard, protected dashboard, business profile, brand directory, competitor & data source management, market & monitoring settings, and platform-admin governance UI.

---

## Quick Start (Windows PowerShell)

```powershell
# 1. Start infrastructure (Docker Desktop must be running)
docker compose up -d --build

# 2. Run migrations & idempotent M03 reference seeds
docker compose exec -T api alembic upgrade head
docker compose exec -T api python -m app.seeds.run_seeds --include-demo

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
- [SignalIntel Brand Identity & Naming Guidelines](docs/signalintel-brand-identity.md)
- [SignalIntel Rebranding Audit](docs/signalintel-rebranding-audit.md)
- [SignalIntel Rebranding Completion Report](docs/signalintel-rebranding-completion-report.md)
- [System Architecture](docs/system-architecture.md)
- [Authentication Architecture](docs/authentication-architecture.md)
- [Multi-Tenancy Architecture](docs/multi-tenancy-architecture.md)
- [Roles & Permissions](docs/roles-and-permissions.md)
- [Authentication & Multi-Tenancy API](docs/authentication-api.md)
- [Database Security & PostgreSQL RLS](docs/database-security.md)
- [Industry Architecture](docs/industry-architecture.md)
- [Brand Directory Architecture](docs/brand-directory-architecture.md)
- [Competitor Management](docs/competitor-management.md)
- [Data Source Governance](docs/data-source-governance.md)
- [Monitoring Configuration](docs/monitoring-configuration.md)
- [Collection Configuration Contract](docs/collection-configuration-contract.md)
- [Milestone 03 API Reference](docs/milestone-03-api.md)
- [AI Competitor Discovery Architecture & Diagrams](docs/ai-competitor-discovery-architecture.md)
- [AI Competitor Discovery API Reference](docs/ai-competitor-discovery-api.md)
- [Development Setup](docs/development-setup.md)
- [Environment Variables](docs/environment-variables.md)
- [Milestone 01 Report](docs/milestone-01-report.md)
- [Milestone 02 Report](docs/milestone-02-report.md)
- [Milestone 03 Report](docs/milestone-03-report.md)
- [Milestone 03 Extension — AI Competitor Discovery Report](docs/milestone-03-extension-competitor-discovery-report.md)
- [Milestone 04 Data Collection Architecture & Diagrams](docs/milestone-04-data-collection-architecture.md)
- [Milestone 04 Data Collection API Reference](docs/milestone-04-data-collection-api.md)
- [Milestone 04 Completion Report](docs/milestone-04-completion-report.md)
