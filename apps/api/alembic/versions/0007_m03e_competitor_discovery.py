"""Add AI Competitor Discovery tables and extend competitors table (M03 Extension).

Revision ID: 0007_m03e_competitor_discovery
Revises: 0006_m03_rls_and_grants
Create Date: 2026-12-28 08:45:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_m03e_competitor_discovery"
down_revision: str | Sequence[str] | None = "0006_m03_rls_and_grants"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "business_website_analyses",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "business_profile_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("business_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("website_url", sa.String(512), nullable=False),
        sa.Column("normalized_domain", sa.String(255), nullable=False),
        sa.Column("analysis_status", sa.String(32), nullable=False, server_default="completed"),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("business_profile_version", sa.String(64), nullable=False),
        sa.Column("market_context_hash", sa.String(64), nullable=False),
        sa.Column("extracted_business_profile_json", sa.JSON(), nullable=False),
        sa.Column("source_evidence_json", sa.JSON(), nullable=False),
        sa.Column("model_name", sa.String(80), nullable=False),
        sa.Column("prompt_version", sa.String(32), nullable=False),
        sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_business_website_analyses_org_id", "business_website_analyses", ["organization_id"]
    )
    op.create_index(
        "ix_business_website_analyses_cache_lookup",
        "business_website_analyses",
        ["organization_id", "business_profile_id", "normalized_domain", "market_context_hash"],
    )

    op.create_table(
        "competitor_discovery_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "requested_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "business_profile_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("business_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "organization_market_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organization_markets.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "business_analysis_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("business_website_analyses.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.Column("configuration_snapshot_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(40), nullable=False, server_default="queued"),
        sa.Column(
            "current_stage",
            sa.String(48),
            nullable=False,
            server_default="validating_configuration",
        ),
        sa.Column("progress_percentage", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("requested_competitor_count", sa.Integer(), nullable=False),
        sa.Column("effective_competitor_limit", sa.Integer(), nullable=False),
        sa.Column("candidate_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("validated_candidate_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("added_competitor_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped_candidate_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("model_name", sa.String(80), nullable=True),
        sa.Column("prompt_version", sa.String(32), nullable=True),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_competitor_discovery_jobs_org_id", "competitor_discovery_jobs", ["organization_id"]
    )
    op.create_index(
        "ix_competitor_discovery_jobs_org_created",
        "competitor_discovery_jobs",
        ["organization_id", "created_at"],
    )
    op.create_index(
        "uq_competitor_discovery_jobs_one_active_per_org",
        "competitor_discovery_jobs",
        ["organization_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
        sqlite_where=sa.text("status IN ('queued', 'running')"),
    )
    op.create_index(
        "uq_competitor_discovery_jobs_org_idempotency",
        "competitor_discovery_jobs",
        ["organization_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
        sqlite_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "competitor_discovery_candidates",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "discovery_job_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("competitor_discovery_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "existing_brand_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("brands.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("brand_name", sa.String(160), nullable=False),
        sa.Column("official_website_url", sa.String(512), nullable=True),
        sa.Column("normalized_domain", sa.String(255), nullable=True),
        sa.Column("business_description", sa.Text(), nullable=False, server_default=""),
        sa.Column("primary_industry", sa.String(120), nullable=True),
        sa.Column("primary_niche", sa.String(120), nullable=True),
        sa.Column("target_markets_json", sa.JSON(), nullable=False),
        sa.Column("business_model", sa.String(64), nullable=True),
        sa.Column("product_categories_json", sa.JSON(), nullable=False),
        sa.Column("competitor_type", sa.String(32), nullable=False, server_default="direct"),
        sa.Column("score_breakdown_json", sa.JSON(), nullable=False),
        sa.Column("relevance_score", sa.Integer(), nullable=True),
        sa.Column("relevance_classification", sa.String(32), nullable=True),
        sa.Column("discovery_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("validation_status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("selection_status", sa.String(32), nullable=False, server_default="discovered"),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("rank", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_discovery_candidates_org_id", "competitor_discovery_candidates", ["organization_id"]
    )
    op.create_index(
        "ix_discovery_candidates_job_id", "competitor_discovery_candidates", ["discovery_job_id"]
    )

    op.create_table(
        "competitor_discovery_evidence",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "discovery_job_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("competitor_discovery_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "candidate_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("competitor_discovery_candidates.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("source_url", sa.String(1024), nullable=False),
        sa.Column("source_title", sa.String(300), nullable=False, server_default=""),
        sa.Column(
            "evidence_type", sa.String(48), nullable=False, server_default="search_grounding"
        ),
        sa.Column("supported_claim", sa.Text(), nullable=False, server_default=""),
        sa.Column("short_evidence_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("retrieval_method", sa.String(48), nullable=False),
        sa.Column("grounding_reference", sa.String(512), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("validation_status", sa.String(32), nullable=False, server_default="verified"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_discovery_evidence_org_id", "competitor_discovery_evidence", ["organization_id"]
    )
    op.create_index(
        "ix_discovery_evidence_job_id", "competitor_discovery_evidence", ["discovery_job_id"]
    )
    op.create_index(
        "ix_discovery_evidence_candidate_id", "competitor_discovery_evidence", ["candidate_id"]
    )

    op.create_table(
        "ai_usage_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "discovery_job_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("competitor_discovery_jobs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("ai_operation", sa.String(64), nullable=False),
        sa.Column("model_name", sa.String(80), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column(
            "search_grounding_used", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("search_grounding_queries", sa.Integer(), nullable=True),
        sa.Column("request_duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("request_status", sa.String(32), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_cost_usd", sa.Numeric(12, 6), nullable=True),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ai_usage_logs_org_id", "ai_usage_logs", ["organization_id"])
    op.create_index("ix_ai_usage_logs_job_id", "ai_usage_logs", ["discovery_job_id"])

    # Extend existing competitors table safely (all existing rows default to 'manual')
    op.add_column(
        "competitors",
        sa.Column("addition_method", sa.String(32), nullable=False, server_default="manual"),
    )
    op.add_column(
        "competitors",
        sa.Column(
            "discovery_job_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("competitor_discovery_jobs.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "competitors",
        sa.Column(
            "discovery_candidate_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("competitor_discovery_candidates.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("competitors", sa.Column("relevance_score", sa.Integer(), nullable=True))
    op.add_column(
        "competitors", sa.Column("relevance_classification", sa.String(32), nullable=True)
    )
    op.add_column("competitors", sa.Column("discovery_reason", sa.Text(), nullable=True))
    op.add_column(
        "competitors", sa.Column("discovered_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "competitors", sa.Column("discovery_metadata_version", sa.String(16), nullable=True)
    )
    op.create_index(
        "ix_competitors_org_addition_method",
        "competitors",
        ["organization_id", "addition_method"],
    )


def downgrade() -> None:
    op.drop_index("ix_competitors_org_addition_method", table_name="competitors")
    op.drop_column("competitors", "discovery_metadata_version")
    op.drop_column("competitors", "discovered_at")
    op.drop_column("competitors", "discovery_reason")
    op.drop_column("competitors", "relevance_classification")
    op.drop_column("competitors", "relevance_score")
    op.drop_column("competitors", "discovery_candidate_id")
    op.drop_column("competitors", "discovery_job_id")
    op.drop_column("competitors", "addition_method")

    op.drop_table("ai_usage_logs")
    op.drop_table("competitor_discovery_evidence")
    op.drop_table("competitor_discovery_candidates")
    op.drop_table("competitor_discovery_jobs")
    op.drop_table("business_website_analyses")
