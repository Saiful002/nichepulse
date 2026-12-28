# SignalIntel — System Architecture (Milestone 01)

## 1. Architectural Overview

SignalIntel is designed as a **modular monolith** with clearly separated layers so domain modules can evolve cleanly without premature microservice overhead.

```text
+------------------------------------------------------+
|  Frontend (Next.js 15 · React · JavaScript Only)     |
|  http://localhost:3000                               |
+--------------------------+---------------------------+
                           | HTTP / JSON (CORS + X-Request-ID)
                           v
+------------------------------------------------------+
|  Backend API (FastAPI · Pydantic v2 · Uvicorn)       |
|  http://localhost:8000/api/v1                        |
|  - RequestIDMiddleware (tracing & sanitization)      |
|  - Structured JSON Logging                           |
|  - Centralized Exception Handlers                    |
+---------------+------------------------+-------------+
                | SQLAlchemy 2.x         | redis-py
                | + Psycopg 3            |
                v                        v
+---------------------------+  +-----------------------+
|  PostgreSQL 16            |  |  Redis 7              |
|  Primary relational store |  |  Cache & future queue |
|  Managed via Alembic      |  |  AOF persistence      |
+---------------------------+  +-----------------------+
```

---

## 2. Component Responsibilities

### Frontend (`apps/web`)
- Built with Next.js App Router using **JavaScript only** (`.js` / `.jsx`) and Tailwind CSS.
- Communicates with the FastAPI backend via `lib/api.js` using `NEXT_PUBLIC_API_URL`.
- Never stores secrets or enforces business security rules alone.

### Backend API (`apps/api`)
- `app/main.py`: FastAPI factory (`create_app`), lifespan management, CORS, middleware, and router mounting under `/api/v1`.
- `app/core/config.py`: Centralized `Pydantic Settings` validation with fail-fast checks for required environment variables (`DATABASE_URL`, `REDIS_URL`).
- `app/core/logging.py`: Single-line JSON structured logging with UTC timestamps, log level, module name, and `contextvars`-backed `request_id`.
- `app/core/exceptions.py`: Standardized error envelope (`success: false`, `error: {code, message, request_id, field_errors}`) that suppresses internal stack traces and secrets.
- `app/middleware/request_id.py`: Accepts safe incoming `X-Request-ID` headers (`^[A-Za-z0-9._-]{1,128}$`) or generates a UUIDv4, preventing log injection.
- `app/db/`: SQLAlchemy 2.x `DeclarativeBase` with naming conventions (`base.py`), connection pooling and dependency injection (`session.py`), and safe PostgreSQL/Redis readiness checks (`health.py`).
- `alembic/`: Version-controlled database migration environment wired directly to `Base.metadata` and `get_settings().database_url`.

### PostgreSQL (`postgres` service)
- Primary relational database (`nichepulse`) with persistent volume (`nichepulse_postgres_data`) and `pg_isready` health check.
- Bound to `127.0.0.1:5432` on the host in local Docker Compose.

### Redis (`redis` service)
- In-memory store (`redis:7-alpine`) configured with AOF persistence (`nichepulse_redis_data`) and `redis-cli ping` health check.
- Prepared for future Celery background workers and caching in subsequent milestones.

---

## 3. Service Communication & Security Boundaries

- **Web -> API**: Public HTTP/JSON with explicit CORS origin allow-listing (`CORS_ORIGINS`) and exposed `X-Request-ID` header.
- **API -> PostgreSQL / Redis**: Internal Docker network (`nichepulse_net`) using credentials injected strictly via environment variables.
- **Error Isolation**: Readiness checks catch `SQLAlchemyError` and `RedisError`, returning HTTP 503 with generic messages and zero leaked credentials or tracebacks.
