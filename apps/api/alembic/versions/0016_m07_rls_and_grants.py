"""Enable PostgreSQL RLS on all Milestone 07 tenant billing tables and grant to nichepulse_app.

Revision ID: 0016_m07_rls_and_grants
Revises: 0015_m07_billing_engine
Create Date: 2027-01-02 04:31:00+00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0016_m07_rls_and_grants"
down_revision: str | Sequence[str] | None = "0015_m07_billing_engine"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_GLOBAL_TABLES = ("plans", "plan_versions", "plan_prices", "webhook_events")
_TENANT_TABLES = (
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

    all_tables = ", ".join(_GLOBAL_TABLES + _TENANT_TABLES)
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
