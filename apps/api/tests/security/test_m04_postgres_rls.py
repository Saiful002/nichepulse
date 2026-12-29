"""Real PostgreSQL RLS verification for all 8 Milestone 04 tables under nichepulse_app."""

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
def test_m04_collection_tables_enforce_postgresql_rls() -> None:
    db_url = _get_app_db_url()
    if not db_url:
        pytest.skip("PostgreSQL app URL not configured for RLS test.")

    engine = create_engine(db_url, pool_pre_ping=True)
    m04_tables = (
        "collection_jobs",
        "raw_observations",
        "normalized_products",
        "product_variants",
        "product_snapshots",
        "price_snapshots",
        "detected_changes",
        "change_intelligence_records",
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
                {"tables": list(m04_tables)},
            ).all()
            assert len(rows) == 8
            for tbl, enabled, forced in rows:
                assert enabled is True, f"RLS not enabled on {tbl}"
                assert forced is True, f"FORCE RLS not enabled on {tbl}"

            # Fail-closed check without app.current_organization_id
            for tbl in m04_tables:
                assert conn.execute(text(f"SELECT count(*) FROM {tbl};")).scalar_one() == 0

            # Verify tenant isolation on collection_jobs
            user_id = uuid.uuid4()
            org_a, org_b = uuid.uuid4(), uuid.uuid4()
            mkt_a, comp_a, src_id, job_a = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
            now = datetime.now(UTC)

            conn.execute(
                text(
                    "INSERT INTO users (id, email, normalized_email, password_hash, full_name, "
                    "platform_role, is_active, is_email_verified, created_at, updated_at) "
                    "VALUES (:u, :e, :e, 'h', 'M04 RLS', 'user', true, true, :now, :now)"
                ),
                {"u": user_id, "e": f"m04rls-{user_id.hex[:8]}@example.com", "now": now},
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
                    "VALUES (:o, 'M04 A', :s, :u, 'active', 'UTC', 'US', 'USD', :now, :now)"
                ),
                {"o": org_a, "s": f"m04-a-{org_a.hex[:8]}", "u": user_id, "now": now},
            )
            conn.execute(
                text(
                    "INSERT INTO organization_markets (id, organization_id, country_code, "
                    "language_code, currency_code, timezone, is_primary, status, created_at, "
                    "updated_at) VALUES (:m, :o, 'US', 'en-US', 'USD', 'UTC', true, 'active', "
                    ":now, :now)"
                ),
                {"m": mkt_a, "o": org_a, "now": now},
            )
            conn.execute(
                text(
                    "INSERT INTO competitors (id, organization_id, organization_market_id, "
                    "custom_brand_name, competitor_type, priority, tracking_status, "
                    "private_notes, addition_method, created_at, updated_at) "
                    "VALUES (:c, :o, :m, 'Comp A', 'direct', 'medium', 'configured', '', "
                    "'manual', :now, :now)"
                ),
                {"c": comp_a, "o": org_a, "m": mkt_a, "now": now},
            )
            conn.execute(
                text(
                    "INSERT INTO data_sources (id, source_name, source_type, canonical_url, "
                    "normalized_url, domain, collection_method, verification_status, "
                    "lifecycle_status, created_at, updated_at) "
                    "VALUES (:s, 'Src A', 'product_page', 'https://a.example/p', "
                    "'https://a.example/p', 'a.example', 'authorized_http_retrieval', "
                    "'verified', 'approved', :now, :now)"
                ),
                {"s": src_id, "now": now},
            )
            conn.execute(
                text(
                    "INSERT INTO collection_jobs (id, organization_id, competitor_id, source_id, "
                    "job_type, status, current_stage, progress_percentage, pages_discovered, "
                    "pages_processed, failed_resources, observations_created, changes_detected, "
                    "retry_count, created_at, updated_at) "
                    "VALUES (:j, :o, :c, :s, 'manual', 'queued', 'validating_governance', "
                    "0, 0, 0, 0, 0, 0, 0, :now, :now)"
                ),
                {"j": job_a, "o": org_a, "c": comp_a, "s": src_id, "now": now},
            )
            assert (
                conn.execute(
                    text("SELECT count(*) FROM collection_jobs WHERE id = :j"), {"j": job_a}
                ).scalar_one()
                == 1
            )

            # Switch tenant context to Org B -> Org A's job must be invisible
            conn.execute(
                text("SELECT set_config('app.current_organization_id', :o, true);"),
                {"o": str(org_b)},
            )
            assert (
                conn.execute(
                    text("SELECT count(*) FROM collection_jobs WHERE id = :j"), {"j": job_a}
                ).scalar_one()
                == 0
            )
            conn.rollback()
    finally:
        engine.dispose()
