"""Enable PostgreSQL RLS on all Milestone 06 reporting tables, scheduler helper & grants.

Revision ID: 0014_m06_rls_and_grants
Revises: 0013_m06_reporting_engine
Create Date: 2026-12-31 09:31:00+00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0014_m06_rls_and_grants"
down_revision: str | Sequence[str] | None = "0013_m06_reporting_engine"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_STRICT_TENANT_TABLES = (
    "report_schedules",
    "reports",
    "report_generation_jobs",
    "report_recipients",
    "report_deliveries",
)
_ALL_M06_TABLES = ("report_templates",) + _STRICT_TENANT_TABLES


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    # report_templates: system templates are readable globally; custom templates are strictly tenant-isolated
    op.execute("ALTER TABLE report_templates ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE report_templates FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY rls_report_templates_select ON report_templates
        FOR SELECT
        USING (
            (is_system_template = true AND organization_id IS NULL)
            OR organization_id = app_current_org_id()
        );
        """
    )
    op.execute(
        """
        CREATE POLICY rls_report_templates_write ON report_templates
        FOR ALL
        USING (organization_id = app_current_org_id() AND is_system_template = false)
        WITH CHECK (organization_id = app_current_org_id() AND is_system_template = false);
        """
    )

    for table in _STRICT_TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY rls_{table}_tenant_isolation ON {table}
            USING (organization_id = app_current_org_id())
            WITH CHECK (organization_id = app_current_org_id());
            """
        )

    # SECURITY DEFINER helper so report_scheduler can discover due schedules without bypassing tenant RLS
    op.execute(
        """
        CREATE OR REPLACE FUNCTION scheduler_list_due_report_schedules()
        RETURNS TABLE (
            schedule_id uuid,
            organization_id uuid
        )
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public
        AS $$
            SELECT id AS schedule_id, organization_id
            FROM report_schedules
            WHERE enabled = true
              AND status = 'active'
              AND next_run_at IS NOT NULL
              AND next_run_at <= NOW();
        $$;
        """
    )

    all_tables = ", ".join(_ALL_M06_TABLES)
    op.execute(
        f"""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nichepulse_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON {all_tables} TO nichepulse_app;
                GRANT EXECUTE ON FUNCTION scheduler_list_due_report_schedules() TO nichepulse_app;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute("DROP FUNCTION IF EXISTS scheduler_list_due_report_schedules();")

    for table in reversed(_STRICT_TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS rls_{table}_tenant_isolation ON {table};")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")

    op.execute("DROP POLICY IF EXISTS rls_report_templates_write ON report_templates;")
    op.execute("DROP POLICY IF EXISTS rls_report_templates_select ON report_templates;")
    op.execute("ALTER TABLE report_templates NO FORCE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE report_templates DISABLE ROW LEVEL SECURITY;")
