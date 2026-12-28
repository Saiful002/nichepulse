"""Enable PostgreSQL RLS on all Milestone 03 tenant tables and grant privileges to nichepulse_app.

Revision ID: 0006_m03_rls_and_grants
Revises: 0005_m03_business_config
Create Date: 2026-12-28 08:25:00+00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006_m03_rls_and_grants"
down_revision: str | Sequence[str] | None = "0005_m03_business_config"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TENANT_TABLES = (
    "business_profiles",
    "organization_brands",
    "organization_markets",
    "competitors",
    "monitoring_preferences",
    "competitor_monitoring_overrides",
    "source_subscriptions",
    "review_requests",
    "onboarding_progress",
)

_GLOBAL_TABLES = (
    "industries",
    "brands",
    "brand_industries",
    "brand_aliases",
    "brand_domains",
    "intelligence_categories",
    "data_sources",
    "source_policies",
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    for table in _TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY rls_{table}_tenant_isolation ON {table}
            USING (organization_id = app_current_org_id())
            WITH CHECK (organization_id = app_current_org_id());
            """
        )

    # Strictly-scoped SECURITY DEFINER functions for super_admin review queue
    op.execute(
        """
        CREATE OR REPLACE FUNCTION admin_list_review_requests(
            p_status text DEFAULT NULL,
            p_request_type text DEFAULT NULL
        )
        RETURNS TABLE (
            id uuid,
            organization_id uuid,
            requested_by_user_id uuid,
            request_type varchar,
            target_resource_id uuid,
            submitted_payload_json json,
            status varchar,
            reviewed_by_user_id uuid,
            reviewer_notes text,
            resolved_resource_id uuid,
            created_at timestamptz,
            reviewed_at timestamptz,
            updated_at timestamptz
        )
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT
                r.id, r.organization_id, r.requested_by_user_id, r.request_type,
                r.target_resource_id, r.submitted_payload_json, r.status,
                r.reviewed_by_user_id, r.reviewer_notes, r.resolved_resource_id,
                r.created_at, r.reviewed_at, r.updated_at
            FROM review_requests r
            WHERE EXISTS (
                SELECT 1 FROM users u
                WHERE u.id = app_current_user_id()
                  AND u.platform_role = 'super_admin'
                  AND u.is_active = true
            )
              AND (p_status IS NULL OR r.status = p_status)
              AND (p_request_type IS NULL OR r.request_type = p_request_type)
            ORDER BY r.created_at DESC;
        $$;
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION admin_get_review_request_org(p_request_id uuid)
        RETURNS uuid
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT r.organization_id
            FROM review_requests r
            WHERE r.id = p_request_id
              AND EXISTS (
                SELECT 1 FROM users u
                WHERE u.id = app_current_user_id()
                  AND u.platform_role = 'super_admin'
                  AND u.is_active = true
              )
            LIMIT 1;
        $$;
        """
    )

    all_tables = ", ".join(_TENANT_TABLES + _GLOBAL_TABLES)
    op.execute(
        f"""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nichepulse_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON {all_tables} TO nichepulse_app;
                GRANT EXECUTE ON FUNCTION
                    admin_list_review_requests(text, text),
                    admin_get_review_request_org(uuid)
                TO nichepulse_app;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute("DROP FUNCTION IF EXISTS admin_get_review_request_org(uuid);")
    op.execute("DROP FUNCTION IF EXISTS admin_list_review_requests(text, text);")

    for table in reversed(_TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS rls_{table}_tenant_isolation ON {table};")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")
