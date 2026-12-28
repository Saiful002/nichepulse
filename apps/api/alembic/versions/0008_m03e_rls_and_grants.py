"""Enable PostgreSQL RLS on M03 Extension discovery tables and grant privileges to nichepulse_app.

Revision ID: 0008_m03e_rls_and_grants
Revises: 0007_m03e_competitor_discovery
Create Date: 2026-12-28 08:46:00+00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008_m03e_rls_and_grants"
down_revision: str | Sequence[str] | None = "0007_m03e_competitor_discovery"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TENANT_TABLES = (
    "business_website_analyses",
    "competitor_discovery_jobs",
    "competitor_discovery_candidates",
    "competitor_discovery_evidence",
    "ai_usage_logs",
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

    all_tables = ", ".join(_TENANT_TABLES)
    op.execute(
        f"""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nichepulse_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON {all_tables} TO nichepulse_app;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    for table in reversed(_TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS rls_{table}_tenant_isolation ON {table};")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")
