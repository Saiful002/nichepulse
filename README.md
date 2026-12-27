# NichePulse — AI-Powered Business Intelligence Platform

NichePulse is a subscription-based AI Business Intelligence platform that monitors approved competitor sources, preserves append-only historical observations, analyzes verified evidence with Google Gemini, and delivers personalized weekly intelligence reports.

The initial vertical targets independent **US Skincare and Beauty DTC** brands.

> **Current Status:** Milestone 01 (Project Foundation) implemented. Business domain features (authentication, multi-tenancy, competitor tracking, collection, Gemini analysis, reports, billing) belong to Milestones 02–08.

---

## Planned Platform Capabilities

- Multi-tenant workspaces with PostgreSQL Row-Level Security (RLS)
- Permission-aware competitor & source registry
- Append-only product & price history snapshots
- Bounded, evidence-linked Google Gemini intelligence analysis
- Human-in-the-loop verification queue & weekly report delivery
- Scheduled orchestration via n8n and Celery + Redis

---

## Technology Stack (Milestone 01)

| Layer | Technology |
| --- | --- |
| Backend API | Python 3.12+ · FastAPI · Uvicorn · Pydantic v2 · Pydantic Settings |
| Data & Migrations | SQLAlchemy 2.x · Alembic · Psycopg 3 · PostgreSQL 16 |
| Caching / Broker | Redis 7 |
| Frontend | Next.js 15 (App Router) · React 19 · **JavaScript only** · Tailwind CSS |
| Testing & Quality | Pytest · HTTPX · FastAPI TestClient · Ruff · Black |
| Containers | Docker · Docker Compose |

---

## Folder Structure

```text
nichepulse/
├── apps/
│   ├── api/                 # FastAPI backend, Alembic migrations, Pytest suite
│   └── web/                 # Next.js (JavaScript-only) frontend shell
├── automation/              # n8n workflows (Milestone 07)
├── database/                # Supplemental SQL migrations & seeds
├── docs/                    # Architecture, setup, env vars, milestone reports
├── .env.example             # Environment variable template (safe placeholders)
├── .gitignore
├── docker-compose.yml       # Local multi-service container stack
├── Makefile
└── README.md
```

---

## Quick Start

### 1. Configure Environment Variables

Copy `.env.example` to `.env` and replace placeholder passwords:

```powershell
Copy-Item .env.example .env
```

> Never commit `.env` to Git.

### 2. Run Backend Locally (Windows PowerShell)

```powershell
cd apps\api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Run Frontend Locally (Windows PowerShell)

```powershell
cd apps\web
npm.cmd install
npm.cmd run dev
```

*(On macOS/Linux, use `npm install` and `npm run dev`.)*

### 4. Run Full Stack with Docker Compose

```powershell
docker compose up --build
```

---

## Key Endpoints

- **Frontend:** http://localhost:3000
- **API Docs (Swagger):** http://localhost:8000/docs
- **Liveness Health:** http://localhost:8000/api/v1/health
- **Readiness Health (PostgreSQL + Redis):** http://localhost:8000/api/v1/health/ready

---

## Running Tests & Code Quality Checks

```powershell
cd apps\api
.\.venv\Scripts\pytest.exe
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\black.exe --check app tests
```

---

## Documentation

- [System Architecture](docs/system-architecture.md)
- [Development Setup](docs/development-setup.md)
- [Environment Variables](docs/environment-variables.md)
- [Milestone 01 Report](docs/milestone-01-report.md)
