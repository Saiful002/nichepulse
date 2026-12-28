"""M03.64 — Real PostgreSQL RLS security tests for all Milestone 03 tenant-owned tables."""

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


def test_m03_postgresql_rls_tenant_isolation_all_tables() -> None:
    """Verify real PostgreSQL RLS under restricted nichepulse_app role across M03 tables."""
    engine = _connect_app_engine()
    if engine is None:
        pytest.skip("Live PostgreSQL with nichepulse_app role is not reachable on 127.0.0.1:5432.")

    user_a, user_b = uuid.uuid4(), uuid.uuid4()
    org_a, org_b = uuid.uuid4(), uuid.uuid4()
    market_a, market_b = uuid.uuid4(), uuid.uuid4()
    comp_a, comp_b = uuid.uuid4(), uuid.uuid4()
    now = datetime.now(UTC)

    try:
        with engine.connect() as conn:
            role = conn.execute(
                text(
                    "SELECT current_user, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user"
                )
            ).first()
            assert role[0] == "nichepulse_app"
            assert role[1] is False
            assert role[2] is False

        with engine.begin() as conn:
            for uid, email in (
                (user_a, f"m03_a_{user_a.hex[:6]}@t.com"),
                (user_b, f"m03_b_{user_b.hex[:6]}@t.com"),
            ):
                conn.execute(
                    text(
                        "INSERT INTO users (id, email, normalized_email, password_hash, full_name, "
                        "platform_role, is_active, is_email_verified, created_at, updated_at) "
                        "VALUES (:id, :e, :e, '$argon2id$x', 'RLS', 'user', true, true, :now, :now)"
                    ),
                    {"id": str(uid), "e": email, "now": now},
                )

        # Seed Org A + BusinessProfile A + Market A + Competitor A
        for oid, uid, mid, cid, label in (
            (org_a, user_a, market_a, comp_a, "A"),
            (org_b, user_b, market_b, comp_b, "B"),
        ):
            with engine.begin() as conn:
                conn.execute(
                    text("SELECT set_config('app.current_organization_id', :oid, true)"),
                    {"oid": str(oid)},
                )
                conn.execute(
                    text(
                        "INSERT INTO organizations (id, name, slug, owner_user_id, status, timezone, "
                        "country_code, default_currency, created_at, updated_at) "
                        "VALUES (:oid, :n, :s, :uid, 'active', 'UTC', 'US', 'USD', :now, :now)"
                    ),
                    {
                        "oid": str(oid),
                        "n": f"Org {label}",
                        "s": f"m03-{label.lower()}-{oid.hex[:6]}",
                        "uid": str(uid),
                        "now": now,
                    },
                )
                conn.execute(
                    text(
                        "INSERT INTO business_profiles (id, organization_id, business_name, "
                        "business_description, business_model, company_size_range, "
                        "primary_market_country_code, target_customer_description, "
                        "primary_business_goal, business_objectives_json, onboarding_status, "
                        "created_at, updated_at) "
                        "VALUES (:id, :oid, :n, '', 'dtc_ecommerce', '1-10', 'US', '', 'goal', '[]', 'in_progress', :now, :now)"
                    ),
                    {"id": str(uuid.uuid4()), "oid": str(oid), "n": f"Biz {label}", "now": now},
                )
                conn.execute(
                    text(
                        "INSERT INTO organization_markets (id, organization_id, country_code, "
                        "language_code, currency_code, timezone, is_primary, status, created_at, updated_at) "
                        "VALUES (:mid, :oid, 'US', 'en-US', 'USD', 'UTC', true, 'active', :now, :now)"
                    ),
                    {"mid": str(mid), "oid": str(oid), "now": now},
                )
                conn.execute(
                    text(
                        "INSERT INTO competitors (id, organization_id, organization_market_id, "
                        "custom_brand_name, competitor_type, priority, tracking_status, "
                        "private_notes, created_at, updated_at) "
                        "VALUES (:cid, :oid, :mid, :n, 'direct', 'high', 'pending_review', 'secret', :now, :now)"
                    ),
                    {
                        "cid": str(cid),
                        "oid": str(oid),
                        "mid": str(mid),
                        "n": f"Comp {label}",
                        "now": now,
                    },
                )

        # 1. Missing tenant context fails closed on all M03 tenant tables
        with engine.connect() as conn:
            for tbl in (
                "business_profiles",
                "organization_markets",
                "competitors",
                "review_requests",
                "onboarding_progress",
            ):
                assert conn.execute(text(f"SELECT id FROM {tbl}")).fetchall() == []

        # 2. Tenant A sees ONLY Tenant A rows and cannot mutate/insert Tenant B rows
        with engine.begin() as conn:
            conn.execute(
                text("SELECT set_config('app.current_organization_id', :oid, true)"),
                {"oid": str(org_a)},
            )
            assert [
                str(r[0])
                for r in conn.execute(
                    text("SELECT organization_id FROM business_profiles")
                ).fetchall()
            ] == [str(org_a)]
            assert [
                str(r[0]) for r in conn.execute(text("SELECT id FROM competitors")).fetchall()
            ] == [str(comp_a)]

            upd = conn.execute(
                text("UPDATE competitors SET private_notes = 'hacked' WHERE id = :cb"),
                {"cb": str(comp_b)},
            )
            assert upd.rowcount == 0

            with pytest.raises(ProgrammingError):
                conn.execute(
                    text(
                        "INSERT INTO competitors (id, organization_id, organization_market_id, "
                        "custom_brand_name, competitor_type, priority, tracking_status, "
                        "private_notes, created_at, updated_at) "
                        "VALUES (:cid, :org_b, :mb, 'Cross', 'direct', 'low', 'pending_review', '', :now, :now)"
                    ),
                    {
                        "cid": str(uuid.uuid4()),
                        "org_b": str(org_b),
                        "mb": str(market_b),
                        "now": now,
                    },
                )

        # 3. Pool safety: next connection has no leaked tenant context
        with engine.connect() as conn:
            assert conn.execute(text("SELECT id FROM competitors")).fetchall() == []
    finally:
        try:
            for oid in (org_a, org_b):
                with engine.begin() as conn:
                    conn.execute(
                        text("SELECT set_config('app.current_organization_id', :oid, true)"),
                        {"oid": str(oid)},
                    )
                    conn.execute(
                        text("DELETE FROM organizations WHERE id = :oid"), {"oid": str(oid)}
                    )
            with engine.begin() as conn:
                conn.execute(
                    text("DELETE FROM users WHERE id IN (:ua, :ub)"),
                    {"ua": str(user_a), "ub": str(user_b)},
                )
        finally:
            engine.dispose()
