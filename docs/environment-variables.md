# SignalIntel — Environment Variables Reference

All runtime configuration is supplied via environment variables (or a local `.env` file excluded from Git). Use `.env.example` as the template.

| Variable | Purpose | Required | Default / Example |
| --- | --- | --- | --- |
| `APP_NAME` | Application display name | Optional | `SignalIntel` |
| `APP_ENV` | `development`, `staging`, `production`, or `test` | Optional | `development` |
| `APP_VERSION` | Semantic API version | Optional | `0.2.0` |
| `API_HOST` / `API_PORT` | Uvicorn bind address and port | Optional | `0.0.0.0` / `8000` |
| `ALLOWED_ORIGINS` | Comma-separated allowed browser origins (no `*` in prod) | Optional | `http://localhost:3000,http://127.0.0.1:3000` |
| `TRUSTED_PROXIES` | Comma-separated proxy IPs trusted for `X-Forwarded-For` | Optional | `127.0.0.1,::1` |
| `FRONTEND_URL` / `BACKEND_URL` | Base URLs for email links and API | Optional | `http://localhost:3000` / `http://localhost:8000` |
| `NEXT_PUBLIC_API_URL` | Public API URL for Next.js client/rewrites | Optional | `http://localhost:8000` |
| `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD` | Migration-owner PostgreSQL credentials | Required (Docker) | `nichepulse` / `nichepulse_user` / `CHANGE_ME` |
| `POSTGRES_APP_USER` / `POSTGRES_APP_PASSWORD` | Restricted non-superuser RLS runtime credentials | Required | `nichepulse_app` / `CHANGE_ME_APP` |
| `DATABASE_URL` | Runtime SQLAlchemy URL (`nichepulse_app` role) | **Required** | `postgresql+psycopg://nichepulse_app:CHANGE_ME_APP@postgres:5432/nichepulse` |
| `MIGRATION_DATABASE_URL` | Alembic DDL URL (`nichepulse_user` owner role) | Required (Prod/RLS) | `postgresql+psycopg://nichepulse_user:CHANGE_ME@postgres:5432/nichepulse` |
| `REDIS_URL` | Redis connection URI | **Required** | `redis://redis:6379/0` |
| `JWT_SECRET_KEY` | High-entropy >=32 char signing secret (rejected if placeholder in prod) | **Required (Prod)** | `CHANGE_ME_...` |
| `JWT_ALGORITHM` / `JWT_ISSUER` / `JWT_AUDIENCE` | JWT verification parameters | Optional | `HS256` / `nichepulse` / `signalintel-web` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Short-lived access JWT TTL | Optional | `15` |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Rotating refresh token TTL | Optional | `14` |
| `SESSION_ABSOLUTE_EXPIRE_DAYS` | Hard upper bound on a refresh token family | Optional | `30` |
| `EMAIL_VERIFICATION_EXPIRE_HOURS` | Verification token TTL | Optional | `24` |
| `PASSWORD_RESET_EXPIRE_MINUTES` | Reset token TTL | Optional | `30` |
| `INVITATION_EXPIRE_HOURS` | Workspace invitation TTL | Optional | `72` |
| `AUTH_COOKIE_SECURE` / `AUTH_COOKIE_SAMESITE` | Auth cookie security flags (`true` enforced in prod) | Optional | `false` / `lax` |
| `CSRF_ENABLED` | Enforce Origin + double-submit CSRF validation | Optional | `true` |
| `EMAIL_PROVIDER` | `mailpit`, `resend`, or `console` | Optional | `mailpit` |
| `SMTP_HOST` / `SMTP_PORT` / `EMAIL_FROM` | Local Mailpit SMTP settings & sender address | Optional | `mailpit` / `1025` / `noreply@example.com` |
| `RESEND_API_KEY` | Production Resend API key | Required for `resend` | *(empty in dev)* |
| `AUTH_RATE_LIMIT_ENABLED` | Toggle Redis rate limiting | Optional | `true` |
| `LOGIN_RATE_LIMIT_ATTEMPTS` / `_WINDOW_SECONDS` | Login rate-limit budget (and similar vars for register/reset/resend/refresh/invite) | Optional | `5` / `900` |
| `MAX_WORKSPACES_PER_USER` | Maximum active organizations owned per user | Optional | `5` |
| `LOG_LEVEL` | Structured JSON log level | Optional | `INFO` |
