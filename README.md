# SignalIntel — AI-Powered Business Intelligence Platform

> *"Turn Market Signals Into Business Intelligence."*

SignalIntel helps businesses discover competitors, understand market movements, analyze competitive intelligence, and identify growth opportunities through AI-powered research powered by Google Gemini.

*(Previously branded as NichePulse.)*

> **Current Status:** Milestone 01 (Foundation), Milestone 02 (Auth, Multi-Tenancy, RLS + OAuth), Milestone 03 (Business Config, Brands, Competitors & Source Governance), Milestone 03 Extension (AI Competitor Discovery with Google Gemini), Milestone 04 (Data Collection & Change Intelligence Engine), Milestone 05 (AI-Powered Market Intelligence & Insights Engine), Milestone 06 (Automated Intelligence Reports & Delivery Engine), and **Milestone 07 (Subscription, Billing & SaaS Monetization Engine — Sandbox Ready)** implemented. Production launch hardening belongs to Milestone 08.

---

## Implemented Capabilities (Milestones 01–07)

- **Foundation (M01):** Modular FastAPI monolith, Pydantic v2 settings, structured JSON logging, Request ID tracing, Docker Compose (`api`, `worker`, `web`, `postgres`, `redis`, `mailpit`).
- **Authentication & Sessions (M02 + OAuth):** Argon2id password hashing (15+ char passphrases), short-lived JWT access cookies (`HttpOnly`), rotating opaque refresh tokens with family replay detection, Google & GitHub OAuth 2.0, email verification, password reset & change, session list & revocation.
- **Multi-Tenancy & RBAC (M02–M03):** Multi-organization workspaces, server-verified tenant context, centralized 29-permission workspace RBAC matrix (`owner`, `admin`, `reviewer`, `member`) + 5 separate platform-admin permissions (`super_admin`), team invitations, workspace switching, and transactional ownership transfer.
- **Business Configuration & Governance (M03):** Hierarchical Industry taxonomy, shared canonical Global Brand Directory with duplicate detection & transactional merge, workspace Business Profiles & Own Brands, Multi-Market configs, Competitor tracking with private notes & workspace limits, Governance-gated Data Sources & versioned fail-closed Source Policies, Monitoring Preferences & per-competitor overrides, Review Request queue, server-derived Onboarding Progress, and versioned `CollectionConfigurationContract` for Milestone 04.
- **AI Competitor Discovery Engine (M03 Extension):** Google Gemini (`google-genai` SDK) + Google Search grounding, SSRF-hardened bounded website analyzer with 168h tenant-isolated cache, deterministic 6-dimension relevance scoring (0–100, threshold 75) & evidence quality gate, strict transactional competitor capacity limits (`<= 10` total, `<= 5` AI-discovered), durable Redis-backed background worker, and full Next.js discovery modal, progress tracker, results, and relevance breakdown UI.
- **Data Collection & Change Intelligence Engine (M04):** Governance-enforced manual & scheduled data collection (`collection-worker` + `collection-scheduler`), modular adapters (`WebsiteAdapter`, `SitemapAdapter`, `StructuredDataAdapter`, `EcommerceAdapter`), conditional HTTP (`ETag`/`Last-Modified`), immutable `RawObservation`, unified product/service normalization & `Decimal` price history, deterministic SHA-256 hashing & deduplicated 11-event change detection, Gemini change interpretation (skipped on unchanged content), and `/dashboard/collection` UI with SVG price history charts.
- **AI-Powered Market Intelligence & Insights Engine (M05):** Failure-isolated intelligence orchestrator over verified M04 observations (`intelligence-worker`), 10 specialized analytical dimensions (Market Trends, Pricing, Product Launches, Customer Sentiment & Complaints, Deterministic 0–100 Product Opportunities, Advertising, Suppliers, Competitor Strategy, and Strategic Recommendations), Google Gemini semantic interpretation with `<UNTRUSTED_EVIDENCE_DATA>` prompt-injection guardrails and hallucination ID filtering, 7 RLS-protected PostgreSQL tables (`0011`–`0012`), 22 REST API endpoints, and `/dashboard/intelligence` + insight evidence detail UI.
- **Automated Intelligence Reports & Delivery Engine (M06):** Immutable, versioned report generation (`report-worker`) and timezone-aware recurring scheduling (`report-scheduler`) reusing validated M05 intelligence, Gemini executive summary synthesis, XSS-safe responsive HTML preview, professional multi-page ReportLab PDF generation with vector charts and quality validation, tenant-isolated artifact storage + short-lived HMAC-SHA256 signed download links, provider-independent email delivery with PDF attachments & retry tracking, subscription entitlement & usage readiness (`$19`/`$49`/`$99`/`$299` plans), 6 RLS-protected PostgreSQL tables (`0013`–`0014`), 34 REST API operations, and `/dashboard/reports` + `/dashboard/reports/[id]` UI.
- **Subscription, Billing & SaaS Monetization Engine (M07):** Provider-independent payment architecture (`MockPaymentProvider` + official `StripePaymentProvider`), 4 versioned commercial plans (`Basic $19`, `Professional $49`, `Custom $99`, `Enterprise $299`) in integer minor units, hosted checkout & customer billing portal, cryptographically verified idempotent webhook ingestion, central Redis-cached entitlement engine enforced across M03–M06, atomic database-locked usage reservations & quota ledger, subscription lifecycle (activation, renewal, upgrade, scheduled downgrade, cancellation, reactivation, grace period, trials), deterministic MRR/ARR/ARPA/churn revenue analytics, 14 PostgreSQL tables (`0015`–`0016`, 10 tenant tables under `FORCE ROW LEVEL SECURITY`), and Next.js `/pricing`, `/dashboard/billing`, checkout result pages, `FeatureGate` components, and `/admin/billing` UI.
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
- [Milestone 05 Market Intelligence Architecture & Diagrams](docs/milestone-05-intelligence-architecture.md)
- [Milestone 05 Market Intelligence API Reference](docs/milestone-05-intelligence-api.md)
- [Milestone 05 Gemini Prompt Catalog](docs/milestone-05-gemini-prompts.md)
- [Milestone 05 Completion Report](docs/milestone-05-completion-report.md)
- [Milestone 06 Reporting Architecture & 15 Mermaid Diagrams](docs/milestone-06-reporting-architecture.md)
- [Milestone 06 Reporting & Delivery API Reference](docs/milestone-06-reporting-api.md)
- [Milestone 06 Email Delivery & Scheduling Guide](docs/milestone-06-email-and-scheduling.md)
- [Milestone 06 Completion Report](docs/milestone-06-completion-report.md)
- [Milestone 07 Billing Architecture & 17 Mermaid Diagrams](docs/milestone-07-billing-architecture.md)
- [Milestone 07 Billing & Admin API Reference](docs/milestone-07-billing-api.md)
- [Milestone 07 Payment Provider Setup & Policies](docs/milestone-07-payment-provider-setup.md)
- [Milestone 07 Completion Report](docs/milestone-07-completion-report.md)
- [Milestone 08 Existing System Audit](docs/milestone-08-existing-system-audit.md)
- [Milestone 08 Vercel Deployment Architecture](docs/milestone-08-deployment-architecture.md)
- [Milestone 08 Production Checklist](docs/milestone-08-production-checklist.md)
- [Milestone 08 Completion Report](docs/milestone-08-completion-report.md)
