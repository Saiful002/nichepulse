"""Milestone 06 Automated Intelligence Reports & Delivery Engine tables.

Revision ID: 0013_m06_reporting_engine
Revises: 0012_m05_rls_and_grants
Create Date: 2026-12-31 09:30:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_m06_reporting_engine"
down_revision: str | Sequence[str] | None = "0012_m05_rls_and_grants"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "report_templates",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("template_name", sa.String(length=160), nullable=False),
        sa.Column(
            "template_type", sa.String(length=48), nullable=False, server_default="professional"
        ),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("section_configuration_json", sa.JSON(), nullable=False),
        sa.Column("design_configuration_json", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "is_system_template", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_report_templates_org_id", "report_templates", ["organization_id"])
    op.create_index(
        "ix_report_templates_type_system",
        "report_templates",
        ["template_type", "is_system_template"],
    )

    op.create_table(
        "report_schedules",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("schedule_name", sa.String(length=160), nullable=False),
        sa.Column(
            "report_type", sa.String(length=48), nullable=False, server_default="weekly_market"
        ),
        sa.Column(
            "template_id",
            sa.Uuid(),
            sa.ForeignKey("report_templates.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "market_id",
            sa.Uuid(),
            sa.ForeignKey("organization_markets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "schedule_frequency", sa.String(length=32), nullable=False, server_default="weekly"
        ),
        sa.Column("schedule_configuration_json", sa.JSON(), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False, server_default="UTC"),
        sa.Column("recipient_configuration_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_status", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_report_schedules_org_id", "report_schedules", ["organization_id"])
    op.create_index(
        "ix_report_schedules_due", "report_schedules", ["enabled", "status", "next_run_at"]
    )

    op.create_table(
        "reports",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "intelligence_run_id",
            sa.Uuid(),
            sa.ForeignKey("intelligence_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "parent_report_id",
            sa.Uuid(),
            sa.ForeignKey("reports.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "schedule_id",
            sa.Uuid(),
            sa.ForeignKey("report_schedules.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("schedule_execution_key", sa.String(length=128), nullable=True),
        sa.Column("report_title", sa.String(length=240), nullable=False),
        sa.Column(
            "report_type", sa.String(length=48), nullable=False, server_default="weekly_market"
        ),
        sa.Column(
            "template_id",
            sa.Uuid(),
            sa.ForeignKey("report_templates.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("template_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "market_id",
            sa.Uuid(),
            sa.ForeignKey("organization_markets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("selected_competitor_ids_json", sa.JSON(), nullable=False),
        sa.Column("selected_categories_json", sa.JSON(), nullable=False),
        sa.Column("section_overrides_json", sa.JSON(), nullable=False),
        sa.Column("reporting_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reporting_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False, server_default="UTC"),
        sa.Column("report_status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("regeneration_reason", sa.String(length=500), nullable=True),
        sa.Column("report_data_snapshot_json", sa.JSON(), nullable=False),
        sa.Column("html_storage_key", sa.String(length=255), nullable=True),
        sa.Column("pdf_storage_key", sa.String(length=255), nullable=True),
        sa.Column("executive_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("total_pages", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "generated_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finalized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_reports_org_id", "reports", ["organization_id"])
    op.create_index("ix_reports_org_created", "reports", ["organization_id", "created_at"])
    op.create_index("ix_reports_org_status", "reports", ["organization_id", "report_status"])
    op.create_index(
        "uq_reports_org_schedule_exec_key",
        "reports",
        ["organization_id", "schedule_execution_key"],
        unique=True,
        postgresql_where=sa.text("schedule_execution_key IS NOT NULL"),
    )

    op.create_table(
        "report_generation_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "report_id",
            sa.Uuid(),
            sa.ForeignKey("reports.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "requested_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("job_type", sa.String(length=32), nullable=False, server_default="manual"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("current_stage", sa.String(length=48), nullable=False, server_default="queued"),
        sa.Column("progress_percentage", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_report_generation_jobs_org_id", "report_generation_jobs", ["organization_id"])
    op.create_index("ix_report_generation_jobs_report_id", "report_generation_jobs", ["report_id"])

    op.create_table(
        "report_recipients",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("normalized_email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("unsubscribed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivery_preferences_json", sa.JSON(), nullable=False),
        sa.Column(
            "created_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id", "normalized_email", name="uq_report_recipients_org_email"
        ),
    )
    op.create_index("ix_report_recipients_org_id", "report_recipients", ["organization_id"])

    op.create_table(
        "report_deliveries",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "report_id",
            sa.Uuid(),
            sa.ForeignKey("reports.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "schedule_id",
            sa.Uuid(),
            sa.ForeignKey("report_schedules.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "recipient_id",
            sa.Uuid(),
            sa.ForeignKey("report_recipients.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("recipient_email", sa.String(length=255), nullable=False),
        sa.Column(
            "delivery_method", sa.String(length=32), nullable=False, server_default="link_and_pdf"
        ),
        sa.Column("provider", sa.String(length=48), nullable=False, server_default="smtp"),
        sa.Column("provider_message_id", sa.String(length=255), nullable=True),
        sa.Column("delivery_status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id", "idempotency_key", name="uq_report_deliveries_org_idempotency"
        ),
    )
    op.create_index("ix_report_deliveries_org_id", "report_deliveries", ["organization_id"])
    op.create_index("ix_report_deliveries_report_id", "report_deliveries", ["report_id"])


def downgrade() -> None:
    op.drop_table("report_deliveries")
    op.drop_table("report_recipients")
    op.drop_table("report_generation_jobs")
    op.drop_table("reports")
    op.drop_table("report_schedules")
    op.drop_table("report_templates")
