# Milestone 08 — Production Database Infrastructure (`M08.06`)

> **Status:** Serverless pooling & migration config implemented and unit-tested (`NullPool` verified); managed Postgres provisioning `Requires external configuration` & owner approval.

---

## 1. Managed PostgreSQL Evaluation & Selection
| Provider | SQLAlchemy + Psycopg 3 | Built-in Pooling | Preview Branching | PITR Backups | Verdict |
|---|---|---|---|---|---|
| **Neon (Vercel Marketplace)** | Native PostgreSQL 16/17 | Built-in PgBouncer (`-pooler` URL) + Direct URL | Native DB branches per PR | Yes (7–30 days on paid tiers) | **Recommended Primary** |
| **Supabase** | Native PostgreSQL 15/16 | Supavisor transaction pooler + Direct URL | Branching on Pro | Daily + PITR add-on | Strong Alternative |
| **Prisma Postgres** | PostgreSQL compatible | Managed pooling | Supported | Managed | Viable |

**Recommendation:** **Neon via Vercel Marketplace** (US East `us-east-1` to match Vercel `iad1`).

---

## 2. Serverless Connection Architecture

```mermaid
flowchart LR
  F1["Vercel Function Instance 1"] --> Pool["Neon PgBouncer Pooled Endpoint (DATABASE_URL)"]
  F2["Vercel Function Instance 2"] --> Pool
  Pool --> PG[("Managed PostgreSQL 16 + RLS (nichepulse_app)")]
  Mig["Controlled Alembic Migration Runner"] -->|"DATABASE_DIRECT_URL (non-pooled)"| PG
```

---

## 3. Implemented SQLAlchemy Hardening (`apps/api/app/db/session.py`)
- **`DB_USE_NULL_POOL=true` (Recommended on Vercel + Neon Pooled URL):** Uses `sqlalchemy.pool.NullPool` so serverless function instances never hold idle connections across invocations.
- **Bounded Fallback Pool:** When `DB_USE_NULL_POOL=false` on Vercel (`VERCEL=1`), caps `pool_size <= 2`, `max_overflow <= 3`, `pool_recycle = 300s`, `pool_timeout = 10s`.
- **Query Timeout:** Passes `-c statement_timeout=30000` (`DB_STATEMENT_TIMEOUT_MS`) to PostgreSQL so runaway queries cannot tie up serverless functions.
- **Direct Migration URL:** `Settings.effective_migration_database_url` resolves `MIGRATION_DATABASE_URL` -> `DATABASE_DIRECT_URL` -> `DATABASE_URL` so Alembic DDL migrations always run on the direct non-pooled connection.

---

## 4. Controlled Production Migration Procedure
1. Confirm target database (`DATABASE_DIRECT_URL`) is NOT local or preview.
2. Create/verify Neon snapshot or PITR restore point.
3. Run `alembic current` and inspect pending revisions (`0001` through `0016_m07_rls_and_grants`).
4. Run `alembic upgrade head` from a controlled CI/operator step (never inside `lifespan` startup).
5. Verify RLS policies (`ENABLE` + `FORCE ROW LEVEL SECURITY`) and least-privilege `nichepulse_app` role grants.
