"""Real PostgreSQL RLS verification for all 10 tenant-owned Milestone 07 billing tables."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine, text

from app.core.config import get_settings


def _get_app_db_url() -> str | None:
    url = os.environ.get("TEST_POSTGRES_APP_URL") or get_settings().database_url
    if not url.startswith("postgresql"):
        return None
    return url.replace("@postgres:", "@127.0.0.1:")


@pytest.mark.integration
def test_m07_billing_tables_enforce_postgresql_rls() -> None:
    db_url = _get_app_db_url()
    if not db_url:
        pytest.skip("PostgreSQL app URL not configured for RLS test.")

    engine = create_engine(db_url, pool_pre_ping=True)
    tenant_tables = (
        "billing_customers",
        "checkout_sessions",
        "subscriptions",
        "subscription_history",
        "usage_events",
        "usage_counters",
        "usage_reservations",
        "invoices",
        "payments",
        "entitlement_overrides",
    )

    try:
        with engine.connect() as conn:
            role_row = conn.execute(
                text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user;")
            ).one()
            assert role_row[0] is False
            assert role_row[1] is False

            rows = conn.execute(
                text(
                    """
                    SELECT relname, relrowsecurity, relforcerowsecurity
                    FROM pg_class
                    WHERE relname = ANY(:tables)
                    ORDER BY relname;
                    """
                ),
                {"tables": list(tenant_tables)},
            ).all()
            assert len(rows) == 10
            for tbl, enabled, forced in rows:
                assert enabled is True, f"RLS not enabled on {tbl}"
                assert forced is True, f"FORCE RLS not enabled on {tbl}"

            # Fail-closed without app.current_organization_id
            for tbl in tenant_tables:
                assert conn.execute(text(f"SELECT count(*) FROM {tbl};")).scalar_one() == 0

            # Verify tenant isolation on billing_customers
            user_id = uuid.uuid4()
            org_a, org_b = uuid.uuid4(), uuid.uuid4()
            cust_a = uuid.uuid4()
            now = datetime.now(UTC)

            conn.execute(
                text(
                    "INSERT INTO users (id, email, normalized_email, password_hash, full_name, "
                    "platform_role, is_active, is_email_verified, created_at, updated_at) "
                    "VALUES (:u, :e, :e, 'h', 'M07 RLS', 'user', true, true, :now, :now)"
                ),
                {"u": user_id, "e": f"m07rls-{user_id.hex[:8]}@example.com", "now": now},
            )
            conn.execute(
                text("SELECT set_config('app.current_user_id', :u, true);"), {"u": str(user_id)}
            )
            conn.execute(
                text("SELECT set_config('app.current_organization_id', :o, true);"),
                {"o": str(org_a)},
            )
            conn.execute(
                text(
                    "INSERT INTO organizations (id, name, slug, owner_user_id, status, timezone, "
                    "country_code, default_currency, created_at, updated_at) "
                    "VALUES (:o, 'M07 A', :s, :u, 'active', 'UTC', 'US', 'USD', :now, :now)"
                ),
                {"o": org_a, "s": f"m07-a-{org_a.hex[:8]}", "u": user_id, "now": now},
            )
            conn.execute(
                text(
                    "INSERT INTO billing_customers (id, organization_id, provider, "
                    "provider_customer_id, billing_email, billing_name, environment, "
                    "created_at, updated_at) "
                    "VALUES (:c, :o, 'mock', :pc, 'a@example.com', 'M07 A', 'test', :now, :now)"
                ),
                {"c": cust_a, "o": org_a, "pc": f"cus_{cust_a.hex[:10]}", "now": now},
            )
            assert (
                conn.execute(
                    text("SELECT count(*) FROM billing_customers WHERE id = :c"), {"c": cust_a}
                ).scalar_one()
                == 1
            )

            # Switch to Org B -> Org A's billing_customer must be invisible
            conn.execute(
                text("SELECT set_config('app.current_organization_id', :o, true);"),
                {"o": str(org_b)},
            )
            assert (
                conn.execute(
                    text("SELECT count(*) FROM billing_customers WHERE id = :c"), {"c": cust_a}
                ).scalar_one()
                == 0
            )
            conn.rollback()
    finally:
        engine.dispose()
