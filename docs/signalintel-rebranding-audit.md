# SignalIntel Rebranding Audit Report (Phase 1)

## 1. Repository & Infrastructure Inventory

| Item | Current Value | Rebranding Plan |
| --- | --- | --- |
| **Workspace Path** | `D:\nichepulse` | Local directory preserved; project identity updated to `SignalIntel` (`signalintel`). |
| **Git Remote (`origin`)** | `https://github.com/Saiful002/nichepulse.git` | `gh` CLI not installed; document exact GitHub Settings rename + `git remote set-url` steps. |
| **Default Branch** | `main` (2 commits: `1a3cc49`, `4be8ad0`) | Preserve commit history and branches untouched. |
| **CI/CD Workflows** | None (`.github/workflows` not present) | N/A. |
| **Backend Package** | `apps/api/pyproject.toml` (`nichepulse-api`) | Rename to `signalintel-api`. |
| **Frontend Package** | `apps/web/package.json` (`nichepulse-web`) | Rename to `signalintel-web`. |
| **Docker Compose** | Containers `nichepulse-*`, network `nichepulse_net`, volumes `nichepulse_postgres_data`, `nichepulse_redis_data` | Rename Compose project/containers/network to `signalintel-*` / `signalintel_net`; **preserve existing volume names** to prevent any database/Redis data loss. |
| **PostgreSQL DB & Roles** | DB `nichepulse`, roles `nichepulse_user` & `nichepulse_app` | **Preserve** existing live DB name, roles, and applied Alembic migrations (`0001`–`0008`) per Phase 5 safety rules. |

---

## 2. Classification of Discovered References

### A. Customer-Facing Branding (Update to `SignalIntel`)
- `apps/web/app/layout.js` (browser title, meta description, Open Graph, Twitter card, favicon/icon)
- `apps/web/app/page.js` (landing page hero, branding, tagline)
- `apps/web/components/TopNav.jsx` (top navigation logo & brand name)
- `apps/web/components/auth/AuthShell.jsx` (auth shell logo & brand name)
- `apps/web/app/(auth)/login/page.js`, `register/page.js`, `verify-email/page.js`, `accept-invitation/page.js`
- `apps/web/app/dashboard/layout.js`, `apps/web/app/dashboard/competitors/[id]/page.js`, `apps/web/components/competitors/ai-discovery-modal.js`
- `apps/api/app/services/email_service.py` (verification, reset, invitation, password-change email templates & subjects)

### B. Internal Application & API Identifiers (Update to `SignalIntel` / `signalintel`)
- `apps/api/app/main.py` (FastAPI title, description, startup/shutdown log messages)
- `apps/api/app/__init__.py`
- `apps/api/app/core/config.py` (`APP_NAME` default `SignalIntel`, `APP_DESCRIPTION`, `JWT_ISSUER` default `signalintel`, `JWT_AUDIENCE` default `signalintel-web`)
- `apps/api/app/core/security.py` (fallback JWT issuer/audience defaults)
- `apps/api/app/models/oauth_account.py` (docstring)
- `apps/api/app/services/competitor_discovery_service.py` (Redis queue keys `signalintel:discovery:queue`, `signalintel:discovery:processing`)
- `apps/api/app/services/website_retrieval_service.py` (User-Agent `SignalIntelBot/1.0`)
- `apps/api/app/workers/discovery_worker.py` (worker startup log)
- `apps/api/pyproject.toml`, `apps/web/package.json`, `Makefile`
- `apps/api/tests/conftest.py`, `apps/api/tests/test_health.py`

### C. Configuration & Infrastructure Identifiers
- `.env.example` (`APP_NAME=SignalIntel`, `APP_DESCRIPTION`, `JWT_ISSUER=signalintel`, `JWT_AUDIENCE=signalintel-web`; preserve `DATABASE_URL` DB/role compatibility)
- `.env` (update `APP_NAME=SignalIntel` safely without modifying secrets, OAuth keys, or live DB credentials)
- `docker-compose.yml` (`name: signalintel`, `signalintel-*` container names & `signalintel_net`, preserving `nichepulse_postgres_data` & `nichepulse_redis_data` volumes)

### D. Database & Historical Migration Identifiers (Intentionally Preserved for Safety)
- `apps/api/alembic/versions/0003_postgresql_rls.py`, `0004_oauth_accounts.py`, `0006_m03_rls_and_grants.py`, `0008_m03e_rls_and_grants.py` (applied historical migrations — immutable)
- `database/migrations/00_init_roles.sql` (existing PostgreSQL runtime role provisioning `nichepulse_app`)
- `apps/api/tests/security/test_*postgres_rls.py` (live PostgreSQL role verification against `nichepulse_app`)

### E. Documentation (Update Current Identity to `SignalIntel`; Historical Traceability Note Where Appropriate)
- `README.md`
- All 19 technical & milestone docs under `docs/`
