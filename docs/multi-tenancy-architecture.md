# SignalIntel — Multi-Tenancy Architecture (Milestone 02)

## 1. Tenant Model

SignalIntel is a multi-tenant B2B SaaS where a single user identity can belong to multiple isolated customer organizations (`organizations`) via `organization_members`.

```mermaid
erDiagram
    users ||--o{ organization_members : "belongs to"
    organizations ||--o{ organization_members : "has members"
    organizations ||--o{ organization_invitations : "sends"
    users ||--o{ auth_sessions : "has sessions"
    organizations ||--o{ audit_logs : "scoped events"
```

### Core Invariants
- Every organization has **exactly one active owner** (enforced by partial unique index `uq_org_members_single_active_owner` and transactional ownership transfer with row locking).
- `organizations.owner_user_id` stays strictly synchronized with the active `owner` membership row.
- An owner cannot be removed or demoted directly; ownership must be transferred via `POST /api/v1/organizations/{organization_id}/transfer-ownership` with password re-verification.

---

## 2. Tenant Context Resolution Pipeline

Every tenant-scoped FastAPI endpoint resolves its `TenantContext` on the server via `app/api/dependencies/tenant.py`:
1. Authenticate user and verify active server-side session (`get_current_auth`).
2. Require verified email (`get_verified_auth`).
3. Extract `organization_id` from route path and/or `X-Organization-ID` header (if both are present and mismatch -> `400 Bad Request`).
4. Verify active organization status and active membership via `verify_user_membership(user_id, org_id)`.
5. Load current role and permissions from `app/core/permissions.py`.
6. Bind PostgreSQL transaction-local RLS context:
   ```sql
   SELECT set_config('app.current_organization_id', :org_id, true);
   SELECT set_config('app.current_user_id', :user_id, true);
   ```
7. Reject unauthorized requests (`403 Forbidden`) before executing business logic.

---

## 3. Workspace Switching & Connection Pool Isolation
- `POST /api/v1/organizations/switch` validates active membership server-side and returns the target workspace details and permissions.
- The frontend `WorkspaceContext` immediately clears cached state for the previous workspace upon switching and sends `X-Organization-ID` on subsequent requests. Every request is still independently authorized on the backend.
- Because `set_config(..., is_local=true)` is **transaction-local**, PostgreSQL automatically clears tenant context upon `COMMIT` or `ROLLBACK`, preventing cross-tenant context leakage across pooled SQLAlchemy connections.

---

## 4. Cross-Tenant Threat Model
| Threat | Defense Layer |
| --- | --- |
| User A modifies URL or `X-Organization-ID` to Org B | Server-side membership verification (`403`) + PostgreSQL RLS (`0 rows`) |
| Removed member reuses cached browser state | Live DB membership check on every request (`403`) |
| Pooled DB connection retains previous tenant ID | Transaction-local `set_config(..., true)` automatically reset on transaction end |
| Direct SQL bug omits `WHERE organization_id = ...` | PostgreSQL `ENABLE` + `FORCE ROW LEVEL SECURITY` on `nichepulse_app` (`NOBYPASSRLS`) fails closed |
