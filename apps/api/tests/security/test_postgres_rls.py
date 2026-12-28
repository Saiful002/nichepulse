"""M02.44 — Real PostgreSQL Row-Level Security (RLS) tests using restricted non-superuser role."""

import os
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError

PG_APP_URL = os.getenv(
    "POSTGRES_RLS_TEST_DATABASE_URL",
    "postgresql+psycopg://nichepulse_app:nichepulse_app_dev_2026@127.0.0.1:5432/nichepulse",
)


def _connect_app_engine():
    engine = create_engine(PG_APP_URL, pool_pre_ping=True, connect_args={"connect_timeout": 2})
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return engine
    except Exception:
        engine.dispose()
        return None


@pytest.mark.integration
def test_postgresql_rls_strict_tenant_isolation_and_pool_safety() -> None:
    """Verify real PostgreSQL RLS using the restricted non-superuser nichepulse_app role."""
    engine = _connect_app_engine()
    if engine is None:
        pytest.skip("Live PostgreSQL with nichepulse_app role is not reachable on 127.0.0.1:5432.")

    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    org_a = uuid.uuid4()
    org_b = uuid.uuid4()
    now = datetime.now(UTC)

    try:
        # 1. Verify runtime role is NOT superuser and does NOT have BYPASSRLS
        with engine.connect() as conn:
            role_row = conn.execute(
                text(
                    "SELECT current_user, rolsuper, rolbypassrls "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            ).first()
            assert role_row is not None
            assert role_row[0] == "nichepulse_app"
            assert role_row[1] is False, "Runtime role must NOT be a PostgreSQL superuser!"
            assert role_row[2] is False, "Runtime role must NOT have BYPASSRLS!"

        # 2. Seed two users & two isolated organizations under their own tenant contexts
        with engine.begin() as conn:
            for uid, email in (
                (user_a, f"rls_a_{user_a.hex[:8]}@test.com"),
                (user_b, f"rls_b_{user_b.hex[:8]}@test.com"),
            ):
                conn.execute(
                    text(
                        "INSERT INTO users (id, email, normalized_email, password_hash, full_name, "
                        "platform_role, is_active, is_email_verified, created_at, updated_at) "
                        "VALUES (:id, :e, :e, '$argon2id$dummy', 'RLS User', 'user', "
                        "true, true, :now, :now)"
                    ),
                    {"id": str(uid), "e": email, "now": now},
                )

        with engine.begin() as conn:
            conn.execute(
                text("SELECT set_config('app.current_organization_id', :oid, true)"),
                {"oid": str(org_a)},
            )
            conn.execute(
                text(
                    "INSERT INTO organizations (id, name, slug, owner_user_id, status, timezone, "
                    "country_code, default_currency, created_at, updated_at) "
                    "VALUES (:oid, 'RLS Org A', :slug, :uid, 'active', 'UTC', "
                    "'US', 'USD', :now, :now)"
                ),
                {
                    "oid": str(org_a),
                    "slug": f"rls-a-{org_a.hex[:8]}",
                    "uid": str(user_a),
                    "now": now,
                },
            )
            conn.execute(
                text(
                    "INSERT INTO organization_members (id, organization_id, user_id, role, status, "
                    "joined_at, created_at, updated_at) "
                    "VALUES (:mid, :oid, :uid, 'owner', 'active', :now, :now, :now)"
                ),
                {"mid": str(uuid.uuid4()), "oid": str(org_a), "uid": str(user_a), "now": now},
            )

        with engine.begin() as conn:
            conn.execute(
                text("SELECT set_config('app.current_organization_id', :oid, true)"),
                {"oid": str(org_b)},
            )
            conn.execute(
                text(
                    "INSERT INTO organizations (id, name, slug, owner_user_id, status, timezone, "
                    "country_code, default_currency, created_at, updated_at) "
                    "VALUES (:oid, 'RLS Org B', :slug, :uid, 'active', 'UTC', "
                    "'US', 'USD', :now, :now)"
                ),
                {
                    "oid": str(org_b),
                    "slug": f"rls-b-{org_b.hex[:8]}",
                    "uid": str(user_b),
                    "now": now,
                },
            )
            conn.execute(
                text(
                    "INSERT INTO organization_members (id, organization_id, user_id, role, status, "
                    "joined_at, created_at, updated_at) "
                    "VALUES (:mid, :oid, :uid, 'owner', 'active', :now, :now, :now)"
                ),
                {"mid": str(uuid.uuid4()), "oid": str(org_b), "uid": str(user_b), "now": now},
            )

        # 3. Missing tenant context MUST fail closed (0 rows returned)
        with engine.connect() as conn:
            orgs_no_ctx = conn.execute(text("SELECT id FROM organizations")).fetchall()
            members_no_ctx = conn.execute(text("SELECT id FROM organization_members")).fetchall()
            assert orgs_no_ctx == []
            assert members_no_ctx == []

        # 4. Org A context sees ONLY Org A and cannot update/delete/insert Org B
        with engine.begin() as conn:
            conn.execute(
                text("SELECT set_config('app.current_organization_id', :oid, true)"),
                {"oid": str(org_a)},
            )
            visible_orgs = [
                str(r[0]) for r in conn.execute(text("SELECT id FROM organizations")).fetchall()
            ]
            assert visible_orgs == [str(org_a)]

            # Cross-tenant UPDATE affects 0 rows
            upd = conn.execute(
                text("UPDATE organizations SET name = 'Hacked' WHERE id = :org_b"),
                {"org_b": str(org_b)},
            )
            assert upd.rowcount == 0

            # Cross-tenant DELETE affects 0 rows
            dele = conn.execute(
                text("DELETE FROM organizations WHERE id = :org_b"),
                {"org_b": str(org_b)},
            )
            assert dele.rowcount == 0

            # Cross-tenant INSERT blocked by WITH CHECK policy
            with pytest.raises(ProgrammingError):
                conn.execute(
                    text(
                        "INSERT INTO organization_members "
                        "(id, organization_id, user_id, role, status, "
                        "joined_at, created_at, updated_at) "
                        "VALUES (:mid, :org_b, :uid, 'member', 'active', :now, :now, :now)"
                    ),
                    {"mid": str(uuid.uuid4()), "org_b": str(org_b), "uid": str(user_a), "now": now},
                )

        # 5. Connection pool isolation: after transaction ends, next checkout has NO leaked context
        with engine.connect() as conn:
            assert conn.execute(text("SELECT id FROM organizations")).fetchall() == []

        # 6. Membership bootstrap function returns only caller's own active memberships
        with engine.begin() as conn:
            conn.execute(
                text("SELECT set_config('app.current_user_id', :uid, true)"), {"uid": str(user_a)}
            )
            boot_a = conn.execute(
                text("SELECT organization_id FROM list_user_organizations(:uid)"),
                {"uid": str(user_a)},
            ).fetchall()
            assert [str(r[0]) for r in boot_a] == [str(org_a)]

            # Trying to query user_b's memberships while current_user_id is user_a returns 0 rows
            boot_b = conn.execute(
                text("SELECT organization_id FROM list_user_organizations(:uid)"),
                {"uid": str(user_b)},
            ).fetchall()
            assert boot_b == []
    finally:
        # Clean up synthetic test records cleanly under each org's tenant context
        try:
            with engine.begin() as conn:
                conn.execute(
                    text("SELECT set_config('app.current_organization_id', :oid, true)"),
                    {"oid": str(org_a)},
                )
                conn.execute(text("DELETE FROM organizations WHERE id = :oid"), {"oid": str(org_a)})
            with engine.begin() as conn:
                conn.execute(
                    text("SELECT set_config('app.current_organization_id', :oid, true)"),
                    {"oid": str(org_b)},
                )
                conn.execute(text("DELETE FROM organizations WHERE id = :oid"), {"oid": str(org_b)})
            with engine.begin() as conn:
                conn.execute(
                    text("DELETE FROM users WHERE id IN (:ua, :ub)"),
                    {"ua": str(user_a), "ub": str(user_b)},
                )
        finally:
            engine.dispose()
