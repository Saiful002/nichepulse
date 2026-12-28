# SignalIntel — Development Setup Guide

## 1. Prerequisites
- **Python:** 3.12+ (tested on Python 3.15.2)
- **Node.js:** 20+ (tested on Node.js v26.13.1 / npm 11.20.0)
- **Git:** 2.40+
- **Docker Desktop** (with WSL 2 Linux Engine running)

---

## 2. Environment Setup
```powershell
cd D:\nichepulse
Copy-Item .env.example .env
```
Update `.env` with local passwords for `POSTGRES_PASSWORD`, `POSTGRES_APP_PASSWORD`, and a >=32-character random `JWT_SECRET_KEY`.

---

## 3. Starting Infrastructure (PostgreSQL, Redis, Mailpit)
```powershell
docker compose up -d postgres redis mailpit
```
- PostgreSQL: `127.0.0.1:5432`
- Redis: `127.0.0.1:6379`
- Mailpit Web Inbox: http://localhost:8025 (SMTP on `127.0.0.1:1025`)

### Provision Restricted RLS Role (Existing Databases)
```powershell
docker compose exec -T postgres psql -U nichepulse_user -d nichepulse -c "CREATE ROLE nichepulse_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD 'YOUR_APP_PASSWORD';"
docker compose exec -T postgres psql -U nichepulse_user -d nichepulse -c "GRANT CONNECT ON DATABASE nichepulse TO nichepulse_app; GRANT USAGE ON SCHEMA public TO nichepulse_app;"
```

---

## 4. Applying Migrations (Alembic)
```powershell
cd D:\nichepulse\apps\api
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\alembic.exe current
```

---

## 5. Running Backend & Frontend Locally

### Backend (FastAPI)
```powershell
cd D:\nichepulse\apps\api
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend (Next.js — JavaScript Only)
```powershell
cd D:\nichepulse\apps\web
npm.cmd install
npm.cmd run dev
```

---

## 6. Testing a Full Auth & Workspace Journey Locally
1. Open http://localhost:3000/register and register a user with a 15+ character passphrase.
2. Open Mailpit at http://localhost:8025, open the verification email, and click **Verify Email Address**.
3. Confirm verification on `/verify-email`, then sign in at http://localhost:3000/login.
4. Create a workspace on `/onboarding/create-workspace` and explore `/dashboard` and `/dashboard/settings/*`.

---

## 7. Running Automated Tests
```powershell
cd D:\nichepulse\apps\api
.\.venv\Scripts\pytest.exe                           # All unit, integration, security & M01 tests
.\.venv\Scripts\pytest.exe tests/security/test_postgres_rls.py  # Live PostgreSQL RLS test
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\black.exe --check app tests
```
