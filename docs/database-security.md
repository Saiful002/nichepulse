# SignalIntel — Database Security & PostgreSQL RLS Guide

## 1. Dual-Role Architecture

SignalIntel separates schema ownership from runtime application access:

| Role | Purpose | Privileges | Env Variable |
| --- | --- | --- | --- |
| `nichepulse_user` | Alembic migrations & DDL owner | Owns tables, runs migrations, creates RLS policies | `MIGRATION_DATABASE_URL` |
| `nichepulse_app` | FastAPI runtime database role | `LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`; `SELECT/INSERT/UPDATE/DELETE` on app tables (`SELECT/INSERT` only on `audit_logs`); `EXECUTE` on bootstrap functions | `DATABASE_URL` |

Provision `nichepulse_app` on an existing database using `database/migrations/00_init_roles.sql`.

---

## 2. Row-Level Security (RLS) Policies (`0003_postgresql_rls`)

`ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` are enabled on:
- `organizations`: `USING (id = app_current_org_id()) WITH CHECK (id = app_current_org_id())`
- `organization_members`: `USING (organization_id = app_current_org_id()) WITH CHECK (organization_id = app_current_org_id())`
- `organization_invitations`: `USING (organization_id = app_current_org_id()) WITH CHECK (organization_id = app_current_org_id())`
- `audit_logs`: `SELECT` restricted to `organization_id = app_current_org_id()`; `INSERT` allowed for `organization_id IS NULL OR organization_id = app_current_org_id()` (append-only; no UPDATE/DELETE granted to `nichepulse_app`).

### Fail-Closed Guarantee
`app_current_org_id()` returns `NULLIF(current_setting('app.current_organization_id', true), '')::uuid`. When unset, `NULL` never equals any UUID, so all `SELECT` queries return 0 rows and all `INSERT`/`UPDATE`/`DELETE` mutations are rejected.

---

## 3. Membership Bootstrap (`SECURITY DEFINER` Functions)
To avoid recursive RLS policies while keeping tenant tables strictly fail-closed, four minimal `SECURITY DEFINER` functions (owned by `nichepulse_user` with fixed `SET search_path = public, pg_temp`) handle pre-tenant bootstrap:
1. `list_user_organizations(p_user_id uuid)` — requires `p_user_id = app_current_user_id()`.
2. `verify_user_membership(p_user_id uuid, p_org_id uuid)` — requires `p_user_id = app_current_user_id()`.
3. `count_user_owned_organizations(p_user_id uuid)` — requires `p_user_id = app_current_user_id()`.
4. `lookup_invitation_by_token_hash(p_token_hash text)` — returns only the single row matching the exact SHA-256 token hash.

---

## 4. Running Migrations & RLS Tests

```powershell
cd D:\nichepulse\apps\api
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\pytest.exe tests/security/test_postgres_rls.py -v
```

### Rollback / Recovery
```powershell
.\.venv\Scripts\alembic.exe downgrade 0001_initial_baseline
```
Always take a PostgreSQL snapshot before downgrading in staging or production.
