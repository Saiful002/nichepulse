# Milestone 08 — GitHub & CI/CD Pipeline (`M08.15`)

> **Status:** `.github/workflows/ci.yml` implemented and all CI commands verified locally; pushing to GitHub `Requires owner approval`.

---

## 1. Preview-to-Production Workflow

```mermaid
flowchart LR
  Feat["feature/* or fix/* branch"] --> PR["Pull Request -> main"]
  PR --> CI["GitHub Actions CI (Ruff, Pytest, JS-Only Guard, Next Build, Secret Scan)"]
  PR --> Prev["Vercel Preview Deployment (Isolated Preview DB/Redis)"]
  CI -->|"All green + Review"| Merge["Merge to main"]
  Merge --> Mig["Controlled Alembic Migration (DATABASE_DIRECT_URL)"]
  Mig --> Prod["Vercel Production Deployment (Web + API)"]
```

---

## 2. CI Jobs Implemented ([.github/workflows/ci.yml](file:///D:/nichepulse/.github/workflows/ci.yml))
1. **`backend-ci`:** Python 3.12, `pip install -r requirements.txt`, `ruff check app tests`, `pytest -q`, and Vercel ASGI entrypoint import verification (`from api.index import app`).
2. **`frontend-ci`:** Strict zero-TypeScript guard (`*.ts`, `*.tsx`, `tsconfig.json` fail CI), Node 22, `npm ci`, `npm run build`.
3. **`secret-hygiene`:** `git grep` scan blocking accidental live Gemini, Paddle, Stripe, or webhook secrets in tracked files.

---

## 3. Rollback Procedure
1. **Application Rollback (Instant):** In Vercel Dashboard -> Deployments -> select last known good deployment -> **Promote to Production** (for Frontend and/or Backend independently).
2. **Environment Variable Rollback:** Restore previous env var values in Vercel Project Settings and redeploy.
3. **Database Compatibility Rule:** Rolling back application code does **not** automatically roll back Alembic schema changes. Always use expand-and-contract (additive) migrations so the previous app version remains compatible with the latest schema; only run `alembic downgrade -1` after taking a fresh DB snapshot.
