# NichePulse — Environment Variables Reference

All runtime configuration is supplied via environment variables (or a local `.env` file excluded from Git). Use `.env.example` as the template.

| Variable | Purpose | Required | Default / Example |
| --- | --- | --- | --- |
| `APP_NAME` | Application display name returned by health endpoints and OpenAPI docs | Optional | `NichePulse` |
| `APP_ENV` | Runtime environment (`development`, `staging`, `production`, `test`) | Optional | `development` |
| `APP_VERSION` | Semantic version exposed by `/api/v1/health` and OpenAPI | Optional | `0.1.0` |
| `API_HOST` | Bind host for Uvicorn | Optional | `0.0.0.0` |
| `API_PORT` | Bind port for Uvicorn (`1`–`65535`) | Optional | `8000` |
| `CORS_ORIGINS` | Comma-separated allowed browser origins for CORS | Optional | `http://localhost:3000,http://127.0.0.1:3000` |
| `POSTGRES_DB` | PostgreSQL database name used by Docker Compose | Required (Docker) | `nichepulse` |
| `POSTGRES_USER` | PostgreSQL username used by Docker Compose | Required (Docker) | `nichepulse_user` |
| `POSTGRES_PASSWORD` | PostgreSQL password used by Docker Compose | Required (Docker) | `CHANGE_ME` |
| `DATABASE_URL` | SQLAlchemy 2.x + Psycopg 3 database connection URI | **Required** | `postgresql+psycopg://nichepulse_user:CHANGE_ME@postgres:5432/nichepulse` |
| `REDIS_URL` | Redis connection URI (`redis://` or `rediss://`) | **Required** | `redis://redis:6379/0` |
| `NEXT_PUBLIC_API_URL` | Public FastAPI base URL used by the Next.js browser client | Optional | `http://localhost:8000` |
| `LOG_LEVEL` | Structured log verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) | Optional | `INFO` |
| `DB_POOL_SIZE` | SQLAlchemy connection pool size | Optional | `5` |
| `DB_MAX_OVERFLOW` | SQLAlchemy max overflow connections | Optional | `10` |
| `HEALTH_CHECK_TIMEOUT_SECONDS` | Timeout in seconds for readiness dependency probes | Optional | `2.0` |

## Security Notes

- Never commit `.env` or real credentials to version control.
- Never place backend secrets in `NEXT_PUBLIC_*` variables; they are embedded in client-side JavaScript bundles.
- Rotate credentials immediately if accidentally exposed.
