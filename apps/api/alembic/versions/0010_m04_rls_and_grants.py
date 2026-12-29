"""Enable PostgreSQL RLS on all Milestone 04 collection tables and grant privileges to nichepulse_app.

Revision ID: 0010_m04_rls_and_grants
Revises: 0009_m04_data_collection
Create Date: 2026-12-29 05:01:00+00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010_m04_rls_and_grants"
down_revision: str | Sequence[str] | None = "0009_m04_data_collection"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TENANT_TABLES = (
    "collection_jobs",
    "raw_observations",
    "normalized_products",
    "product_variants",
    "product_snapshots",
    "price_snapshots",
    "detected_changes",
    "change_intelligence_records",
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

    # Strictly-scoped SECURITY DEFINER helper for the background collection scheduler
    # Returns only minimal IDs/frequencies for enabled subscriptions whose competitors are active
    # and whose DataSources are approved — worker still enforces full tenant RLS & eligibility!
    op.execute(
        """
        CREATE OR REPLACE FUNCTION scheduler_list_active_source_subscriptions()
        RETURNS TABLE (
            subscription_id uuid,
            organization_id uuid,
            competitor_id uuid,
            data_source_id uuid,
            desired_frequency varchar
        )
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT
                s.id,
                s.organization_id,
                s.competitor_id,
                s.data_source_id,
                s.desired_frequency
            FROM source_subscriptions s
            JOIN competitors c ON c.id = s.competitor_id
            JOIN data_sources ds ON ds.id = s.data_source_id
            WHERE s.is_enabled = true
              AND s.competitor_id IS NOT NULL
              AND s.desired_frequency IN ('daily', 'weekly')
              AND c.tracking_status IN ('configured', 'pending_review')
              AND ds.lifecycle_status = 'approved';
        $$;
        """
    )

    all_tables = ", ".join(_TENANT_TABLES)
    op.execute(
        f"""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nichepulse_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON {all_tables} TO nichepulse_app;
                GRANT EXECUTE ON FUNCTION scheduler_list_active_source_subscriptions() TO nichepulse_app;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute("DROP FUNCTION IF EXISTS scheduler_list_active_source_subscriptions();")

    for table in reversed(_TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS rls_{table}_tenant_isolation ON {table};")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")
