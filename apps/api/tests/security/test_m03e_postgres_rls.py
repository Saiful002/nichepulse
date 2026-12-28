"""Real PostgreSQL RLS verification for M03 Extension discovery tables under nichepulse_app."""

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
def test_m03e_discovery_tables_enforce_postgresql_rls() -> None:
    db_url = _get_app_db_url()
    if not db_url:
        pytest.skip("PostgreSQL app URL not configured for RLS test.")

    engine = create_engine(db_url, pool_pre_ping=True)
    org_a = uuid.uuid4()
    org_b = uuid.uuid4()
    user_a = uuid.uuid4()
    bp_a = uuid.uuid4()
    mkt_a = uuid.uuid4()
    job_a = uuid.uuid4()
    now = datetime.now(UTC)

    try:
        with engine.connect() as conn:
            # Verify runtime role is NOT superuser and does NOT have BYPASSRLS
            role_row = conn.execute(
                text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user;")
            ).one()
            assert role_row[0] is False
            assert role_row[1] is False

            # Verify all 5 new M03E tenant tables have relrowsecurity=true AND relforcerowsecurity=true
            rls_rows = conn.execute(
                text(
                    """
                    SELECT relname, relrowsecurity, relforcerowsecurity
                    FROM pg_class
                    WHERE relname IN (
                        'business_website_analyses',
                        'competitor_discovery_jobs',
                        'competitor_discovery_candidates',
                        'competitor_discovery_evidence',
                        'ai_usage_logs'
                    )
                    ORDER BY relname;
                    """
                )
            ).all()
            assert len(rls_rows) == 5
            for tbl, enabled, forced in rls_rows:
                assert enabled is True, f"RLS not enabled on {tbl}"
                assert forced is True, f"FORCE RLS not enabled on {tbl}"

            # Fail-closed check: without app.current_organization_id, SELECT returns 0 rows
            for tbl in (
                "business_website_analyses",
                "competitor_discovery_jobs",
                "competitor_discovery_candidates",
                "competitor_discovery_evidence",
                "ai_usage_logs",
            ):
                cnt = conn.execute(text(f"SELECT count(*) FROM {tbl};")).scalar_one()
                assert cnt == 0

            # Seed Org A + Org B rows inside a rolled-back transaction to test isolation
            conn.execute(
                text(
                    "INSERT INTO users (id, email, normalized_email, password_hash, full_name, "
                    "platform_role, is_active, is_email_verified, created_at, updated_at) "
                    "VALUES (:uid, :em, :em, 'hash', 'RLS User', 'user', true, true, :now, :now)"
                ),
                {"uid": user_a, "em": f"rls-m03e-{user_a.hex[:8]}@example.com", "now": now},
            )
            conn.execute(
                text("SELECT set_config('app.current_user_id', :uid, true);"),
                {"uid": str(user_a)},
            )
            conn.execute(
                text("SELECT set_config('app.current_organization_id', :oid, true);"),
                {"oid": str(org_a)},
            )
            conn.execute(
                text(
                    "INSERT INTO organizations (id, name, slug, owner_user_id, status, timezone, "
                    "country_code, default_currency, created_at, updated_at) "
                    "VALUES (:oa, 'Org A', :sa, :uid, 'active', 'UTC', 'US', 'USD', :now, :now)"
                ),
                {"oa": org_a, "sa": f"org-a-{org_a.hex[:8]}", "uid": user_a, "now": now},
            )
            conn.execute(
                text("SELECT set_config('app.current_organization_id', :oid, true);"),
                {"oid": str(org_b)},
            )
            conn.execute(
                text(
                    "INSERT INTO organizations (id, name, slug, owner_user_id, status, timezone, "
                    "country_code, default_currency, created_at, updated_at) "
                    "VALUES (:ob, 'Org B', :sb, :uid, 'active', 'UTC', 'US', 'USD', :now, :now)"
                ),
                {"ob": org_b, "sb": f"org-b-{org_b.hex[:8]}", "uid": user_a, "now": now},
            )

            # Set tenant context to Org A and insert into M03E tables
            conn.execute(
                text("SELECT set_config('app.current_organization_id', :oid, true);"),
                {"oid": str(org_a)},
            )
            conn.execute(
                text(
                    "INSERT INTO business_profiles (id, organization_id, business_name, "
                    "business_description, business_model, company_size_range, "
                    "primary_market_country_code, target_customer_description, "
                    "primary_business_goal, business_objectives_json, onboarding_status, "
                    "created_at, updated_at) "
                    "VALUES (:bp, :oa, 'Org A Biz', '', 'dtc_ecommerce', '1-10', 'US', '', "
                    "'monitor_competitors', '[]'::json, 'in_progress', :now, :now)"
                ),
                {"bp": bp_a, "oa": org_a, "now": now},
            )
            conn.execute(
                text(
                    "INSERT INTO organization_markets (id, organization_id, country_code, "
                    "language_code, currency_code, timezone, is_primary, status, created_at, "
                    "updated_at) VALUES (:mk, :oa, 'US', 'en-US', 'USD', 'UTC', true, 'active', "
                    ":now, :now)"
                ),
                {"mk": mkt_a, "oa": org_a, "now": now},
            )
            conn.execute(
                text(
                    "INSERT INTO competitor_discovery_jobs (id, organization_id, "
                    "business_profile_id, organization_market_id, configuration_snapshot_json, "
                    "status, current_stage, progress_percentage, requested_competitor_count, "
                    "effective_competitor_limit, candidate_count, validated_candidate_count, "
                    "added_competitor_count, skipped_candidate_count, created_at, updated_at) "
                    "VALUES (:jid, :oa, :bp, :mk, '{}'::json, 'queued', "
                    "'validating_configuration', 0, 5, 5, 0, 0, 0, 0, :now, :now)"
                ),
                {"jid": job_a, "oa": org_a, "bp": bp_a, "mk": mkt_a, "now": now},
            )
            conn.execute(
                text(
                    "INSERT INTO ai_usage_logs (id, organization_id, discovery_job_id, "
                    "ai_operation, model_name, search_grounding_used, request_duration_ms, "
                    "request_status, retry_count, created_at) "
                    "VALUES (:lid, :oa, :jid, 'test', 'gemini-2.5-flash', false, 10, "
                    "'succeeded', 0, :now)"
                ),
                {"lid": uuid.uuid4(), "oa": org_a, "jid": job_a, "now": now},
            )
            conn.execute(
                text(
                    "INSERT INTO business_website_analyses (id, organization_id, "
                    "business_profile_id, website_url, normalized_domain, analysis_status, "
                    "content_hash, business_profile_version, market_context_hash, "
                    "extracted_business_profile_json, source_evidence_json, model_name, "
                    "prompt_version, analyzed_at, expires_at, created_at, updated_at) "
                    "VALUES (:aid, :oa, :bp, 'https://a.example', 'a.example', 'completed', "
                    "'h', 'v1', 'm1', '{}'::json, '[]'::json, 'gemini-2.5-flash', 'v1', "
                    ":now, :exp, :now, :now)"
                ),
                {
                    "aid": uuid.uuid4(),
                    "oa": org_a,
                    "bp": bp_a,
                    "now": now,
                    "exp": now + timedelta(days=7),
                },
            )

            assert (
                conn.execute(
                    text("SELECT count(*) FROM competitor_discovery_jobs WHERE id = :jid"),
                    {"jid": job_a},
                ).scalar_one()
                == 1
            )

            # Switch tenant context to Org B -> Org A's rows MUST be invisible
            conn.execute(
                text("SELECT set_config('app.current_organization_id', :oid, true);"),
                {"oid": str(org_b)},
            )
            assert (
                conn.execute(
                    text("SELECT count(*) FROM competitor_discovery_jobs WHERE id = :jid"),
                    {"jid": job_a},
                ).scalar_one()
                == 0
            )
            assert (
                conn.execute(
                    text("SELECT count(*) FROM ai_usage_logs WHERE discovery_job_id = :jid"),
                    {"jid": job_a},
                ).scalar_one()
                == 0
            )
            assert (
                conn.execute(
                    text(
                        "SELECT count(*) FROM business_website_analyses WHERE business_profile_id = :bp"
                    ),
                    {"bp": bp_a},
                ).scalar_one()
                == 0
            )
            conn.rollback()
    finally:
        engine.dispose()
