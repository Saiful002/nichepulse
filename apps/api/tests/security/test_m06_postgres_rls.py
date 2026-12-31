"""Real PostgreSQL RLS verification for all 6 Milestone 06 tables under nichepulse_app."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, text

from app.core.config import get_settings


def _get_app_db_url() -> str | None:
    url = os.environ.get("TEST_POSTGRES_APP_URL") or get_settings().database_url
    if not url.startswith("postgresql"):
        return None
    return url.replace("@postgres:", "@127.0.0.1:")


@pytest.mark.integration
def test_m06_reporting_tables_enforce_postgresql_rls() -> None:
    db_url = _get_app_db_url()
    if not db_url:
        pytest.skip("PostgreSQL app URL not configured for RLS test.")

    engine = create_engine(db_url, pool_pre_ping=True)
    strict_tables = (
        "report_schedules",
        "reports",
        "report_generation_jobs",
        "report_recipients",
        "report_deliveries",
    )
    all_tables = ("report_templates",) + strict_tables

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
                {"tables": list(all_tables)},
            ).all()
            assert len(rows) == 6
            for tbl, enabled, forced in rows:
                assert enabled is True, f"RLS not enabled on {tbl}"
                assert forced is True, f"FORCE RLS not enabled on {tbl}"

            # Fail-closed check without app.current_organization_id
            for tbl in strict_tables:
                assert conn.execute(text(f"SELECT count(*) FROM {tbl};")).scalar_one() == 0

            # Verify tenant isolation on reports
            user_id = uuid.uuid4()
            org_a, org_b = uuid.uuid4(), uuid.uuid4()
            rep_a = uuid.uuid4()
            now = datetime.now(UTC)

            conn.execute(
                text(
                    "INSERT INTO users (id, email, normalized_email, password_hash, full_name, "
                    "platform_role, is_active, is_email_verified, created_at, updated_at) "
                    "VALUES (:u, :e, :e, 'h', 'M06 RLS', 'user', true, true, :now, :now)"
                ),
                {"u": user_id, "e": f"m06rls-{user_id.hex[:8]}@example.com", "now": now},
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
                    "VALUES (:o, 'M06 A', :s, :u, 'active', 'UTC', 'US', 'USD', :now, :now)"
                ),
                {"o": org_a, "s": f"m06-a-{org_a.hex[:8]}", "u": user_id, "now": now},
            )
            conn.execute(
                text(
                    "INSERT INTO reports (id, organization_id, report_title, report_type, "
                    "template_version, selected_competitor_ids_json, selected_categories_json, "
                    "section_overrides_json, reporting_period_start, reporting_period_end, "
                    "timezone, report_status, version_number, report_data_snapshot_json, "
                    "executive_summary, total_pages, file_size_bytes, created_at, updated_at) "
                    "VALUES (:r, :o, 'RLS Report A', 'weekly_market', 1, '[]'::jsonb, '[]'::jsonb, "
                    "'[]'::jsonb, :pstart, :pend, 'UTC', 'queued', 1, '{}'::jsonb, '', 0, 0, :now, :now)"
                ),
                {
                    "r": rep_a,
                    "o": org_a,
                    "pstart": now - timedelta(days=7),
                    "pend": now,
                    "now": now,
                },
            )
            assert (
                conn.execute(
                    text("SELECT count(*) FROM reports WHERE id = :r"), {"r": rep_a}
                ).scalar_one()
                == 1
            )

            # Switch tenant context to Org B -> Org A's report must be invisible
            conn.execute(
                text("SELECT set_config('app.current_organization_id', :o, true);"),
                {"o": str(org_b)},
            )
            assert (
                conn.execute(
                    text("SELECT count(*) FROM reports WHERE id = :r"), {"r": rep_a}
                ).scalar_one()
                == 0
            )
            conn.rollback()
    finally:
        engine.dispose()
