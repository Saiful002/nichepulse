# SignalIntel — AI-Powered Business Intelligence SaaS

> *"Turn Market Signals Into Business Intelligence."*

**SignalIntel** is a multi-tenant AI Business Intelligence SaaS platform that helps businesses automatically discover competitors, collect verified public market & pricing data, detect product/price changes, analyze market trends and customer sentiment with **Google Gemini**, generate scheduled PDF intelligence reports, and manage recurring SaaS subscriptions.

- **Live Web App (Vercel):** https://signalintel-web.vercel.app
- **Live API Docs (Vercel):** https://signalintel-api.vercel.app/docs
- **GitHub Repository:** https://github.com/Saiful002/signalintel

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **Backend API** | Python 3.12+, FastAPI, Uvicorn, Pydantic v2, Pydantic Settings, HTTPX, BeautifulSoup4 |
| **Frontend Web** | Next.js 15 (App Router), React 19, **JavaScript / JSX only** (zero TypeScript), Tailwind CSS, Lucide Icons |
| **Database & ORM** | PostgreSQL 16 (Neon Serverless in production), SQLAlchemy 2.x, Psycopg 3, Alembic, PostgreSQL Row-Level Security (RLS) |
| **Cache & Queues** | Redis 7 (Upstash TLS in production), lightweight Python Redis workers (Docker) & Upstash QStash / Vercel Cron (Serverless) |
| **AI Engine** | Google Gemini API (`google-genai` SDK, `gemini-3.5-flash-lite`) with Google Search Grounding & USD budget guardrails |
| **Reports & Storage** | ReportLab PDF Engine, HTML Report Renderer, Local Volume (Dev) / Private Vercel Blob (Production) |
| **Auth & Security** | Argon2id password hashing, `HttpOnly` JWT + rotating refresh cookies, CSRF double-submit, Google & GitHub OAuth 2.0, SSRF URL guard |
| **Billing & Email** | Provider-independent Billing (`Paddle Billing` with Payoneer payout path, `Stripe`, `Mock`), Gmail SMTP / Resend / Mailpit |
| **DevOps & CI/CD** | Docker & Docker Compose, Vercel (Frontend + FastAPI Serverless), GitHub Actions CI (`Ruff`, `Pytest`, `Next.js Build`, Secret Scan) |

---

## Core Capabilities

- **Multi-Tenant Auth & RBAC:** Workspaces, organization switching, 29 workspace permissions + platform admin roles, Google/GitHub OAuth, and `FORCE ROW LEVEL SECURITY` on all tenant tables.
- **Business Config & Source Governance:** Industry taxonomy, shared canonical Global Brand Directory, multi-market setup, competitor tracking, and fail-closed data source policy governance.
- **AI Competitor Discovery:** Bounded website analysis + Google Gemini Search Grounding with deterministic 0–100 relevance scoring and strict workspace limits (`<= 10` total, `<= 5` AI-discovered).
- **Data Collection & Change Detection:** Modular adapters (`Website`, `Sitemap`, `StructuredData`, `Ecommerce`), immutable raw observations, normalized product/price history, and 11-event change detection.
- **AI Market Intelligence:** 10 analytical dimensions (Market Trends, Pricing, Launches, Sentiment, Complaints, Opportunities, Advertising, Suppliers, Competitor Strategy, Recommendations) backed by traceable evidence.
- **Automated PDF Reports & Email Delivery:** Versioned multi-page ReportLab PDF reports, HTML preview, timezone-aware weekly/monthly schedules, HMAC-signed downloads, and email delivery.
- **SaaS Billing & Production Readiness:** 4 recurring monthly tiers (`$19 / $49 / $99 / $299`), entitlement & quota enforcement, HMAC webhooks, Vercel serverless deployment, Gemini USD budget caps, and structured redacted logging.

---

## How to Clone & Run Locally (Step-by-Step)

### Prerequisites
Make sure you have the following installed on your machine:
- **Git**
- **Docker Desktop** *(Recommended — runs PostgreSQL, Redis, Mailpit, API, Workers, and Web automatically)*
- *(Optional, for manual local dev without Docker)* **Python 3.12+** and **Node.js 20+**

---

### Step 1 — Clone the Repository

```bash
git clone https://github.com/Saiful002/signalintel.git
cd signalintel
```

### Step 2 — Configure Environment Variables

Copy the example environment file to `.env`:

**Windows (PowerShell):**
```powershell
Copy-Item .env.example .env
```

**macOS / Linux:**
```bash
cp .env.example .env
```

Open `.env` and set at least the required local values:
- `POSTGRES_PASSWORD` (e.g. `signalintel_local_dev_2026`)
- `JWT_SECRET_KEY` (any random 32+ character string)
- `GEMINI_API_KEY` *(required for AI Competitor Discovery, Intelligence, and Executive Summaries)*
- *(Optional)* `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`, `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET`, `PADDLE_API_KEY` / `PADDLE_WEBHOOK_SECRET`, or Gmail SMTP credentials (`EMAIL_PROVIDER=mailpit` works out of the box with zero setup!)

---

### Step 3 — Run the Application

#### Option A: Run Everything with Docker Compose (Recommended)

1. **Start Docker Desktop**, then build and launch all services:
   ```bash
   docker compose up -d --build
   ```

2. **Run database migrations & seed initial reference data:**
   ```bash
   docker compose exec -T api alembic upgrade head
   docker compose exec -T api python -m app.seeds.run_seeds --include-demo
   ```

3. **Verify all containers are healthy:**
   ```bash
   docker compose ps
   ```

---

#### Option B: Run Manually Without Docker (API + Web Locally)

*(Requires PostgreSQL and Redis running locally, or start just `postgres`, `redis`, `mailpit` via `docker compose up -d postgres redis mailpit`.)*

1. **Start the FastAPI Backend (`apps/api`):**
   ```powershell
   cd apps/api
   python -m venv .venv
   # Windows PowerShell:
   .\.venv\Scripts\Activate.ps1
   # macOS / Linux:
   # source .venv/bin/activate

   pip install -r requirements.txt
   alembic upgrade head
   python -m app.seeds.run_seeds --include-demo
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

2. **Start the Next.js Frontend (`apps/web`) in a second terminal:**
   ```bash
   cd apps/web
   npm ci
   npm run dev
   ```

---

### Step 4 — Access the Local Application

| Service | Local URL |
|---|---|
| **SignalIntel Web App** | http://localhost:3000 |
| **Backend Swagger API Docs** | http://localhost:8000/docs |
| **API Liveness & Readiness** | http://localhost:8000/api/v1/health & `/api/v1/health/ready` |
| **Mailpit Dev Email Inbox** | http://localhost:8025 |

---

### Step 5 — Run Automated Tests & Linters

**Backend (Pytest, Ruff, Black):**
```powershell
cd apps/api
.\.venv\Scripts\pytest.exe -q
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\black.exe --check app tests
```

**Frontend (Production Build Check):**
```bash
cd apps/web
npm run build
```

**Stop Docker Services:**
```bash
docker compose down
```

---

## Repository Structure

```text
signalintel/
├── apps/
│   ├── api/                 # FastAPI Python backend + Alembic migrations + Vercel ASGI entrypoint
│   └── web/                 # Next.js 15 App Router frontend (JavaScript/JSX only)
├── .github/workflows/       # GitHub Actions CI (Ruff, Pytest, JS-only guard, Next.js build, secret scan)
├── docs/                    # Architecture diagrams, API references, and technical documentation
├── docker-compose.yml       # Local full-stack Docker orchestration
├── .env.example             # Documented environment variable template
└── README.md
```

---

## Documentation

- [System Architecture](docs/system-architecture.md)
- [Development Setup](docs/development-setup.md)
- [Environment Variables](docs/environment-variables.md)
- [Authentication & Multi-Tenancy Architecture](docs/authentication-architecture.md) | [Roles & Permissions](docs/roles-and-permissions.md) | [Database Security & RLS](docs/database-security.md)
- [Industry, Brand, Competitor & Source Governance](docs/milestone-03-report.md) | [AI Competitor Discovery](docs/milestone-03-extension-competitor-discovery-report.md)
- [Data Collection & Change Intelligence Engine](docs/milestone-04-completion-report.md)
- [AI Market Intelligence & Insights Engine](docs/milestone-05-completion-report.md)
- [Automated PDF Reports & Email Delivery](docs/milestone-06-completion-report.md)
- [Subscription, Billing & SaaS Monetization](docs/milestone-07-completion-report.md)
- [Vercel Production Deployment Architecture](docs/milestone-08-deployment-architecture.md) | [Production Launch Checklist](docs/milestone-08-production-checklist.md) | [Production Readiness Report](docs/milestone-08-completion-report.md)
