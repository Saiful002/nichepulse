# NichePulse — Development Setup Guide

## 1. Prerequisites

- **Python**: 3.12+ (tested on Python 3.15.2)
- **Node.js**: 20+ (tested on Node.js v26.13.1 / npm 11.20.0)
- **Git**: 2.40+
- **Docker & Docker Compose** (Docker Desktop on Windows with WSL 2): required to run PostgreSQL, Redis, and the full containerized stack locally.

---

## 2. Environment Configuration

From the repository root (`nichepulse/`):

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set a strong local `POSTGRES_PASSWORD` (matching the password in `DATABASE_URL`).
If running the FastAPI backend directly on your host machine while PostgreSQL and Redis run in Docker, use `localhost` in `DATABASE_URL` and `REDIS_URL`:

```env
DATABASE_URL=postgresql+psycopg://nichepulse_user:YOUR_PASSWORD@localhost:5432/nichepulse
REDIS_URL=redis://localhost:6379/0
```

---

## 3. Backend Setup (FastAPI)

### Windows PowerShell

```powershell
cd apps\api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Start the development server:

```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

### macOS / Linux

```bash
cd apps/api
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

---

## 4. Database Migrations (Alembic)

With PostgreSQL running and `DATABASE_URL` configured:

```powershell
cd apps\api
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\alembic.exe current
```

To test rollback:

```powershell
.\.venv\Scripts\alembic.exe downgrade base
```

---

## 5. Frontend Setup (Next.js — JavaScript Only)

### Windows PowerShell

*(Note: If PowerShell ExecutionPolicy blocks `npm.ps1`, use `npm.cmd`.)*

```powershell
cd apps\web
npm.cmd install
npm.cmd run dev
```

### macOS / Linux

```bash
cd apps/web
npm install
npm run dev
```

Open http://localhost:3000.

---

## 6. Docker Compose Full Stack

Start PostgreSQL, Redis, FastAPI, and Next.js together:

```powershell
docker compose up --build
```

Stop services:

```powershell
docker compose down
```

---

## 7. Running Tests & Linters

```powershell
cd apps\api
.\.venv\Scripts\pytest.exe
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\black.exe --check app tests
```

---

## 8. Troubleshooting

- **PowerShell `npm.ps1 cannot be loaded` error**: Use `npm.cmd` instead of `npm`, or run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
- **`/api/v1/health/ready` returns HTTP 503**: Verify PostgreSQL and Redis are running and reachable at `DATABASE_URL` and `REDIS_URL`.
- **`ValidationError` on startup**: Ensure `.env` exists and both `DATABASE_URL` and `REDIS_URL` are set with valid schemes.
- **Docker command not found**: Install Docker Desktop for Windows (and enable WSL 2 via `wsl --install`) before running `docker compose up --build`.
