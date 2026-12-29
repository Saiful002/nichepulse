"""Add SignalIntel Milestone 05 Market Intelligence & Insights Engine tables.

Revision ID: 0011_m05_intelligence_engine
Revises: 0010_m04_rls_and_grants
Create Date: 2026-12-29 08:10:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_m05_intelligence_engine"
down_revision: str | Sequence[str] | None = "0010_m04_rls_and_grants"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "intelligence_runs",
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
            "market_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organization_markets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("run_type", sa.String(32), nullable=False, server_default="full_analysis"),
        sa.Column("analysis_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("analysis_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("selected_competitor_ids_json", sa.JSON(), nullable=False),
        sa.Column("selected_categories_json", sa.JSON(), nullable=False),
        sa.Column("data_coverage_json", sa.JSON(), nullable=False),
        sa.Column("warnings_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column(
            "current_stage", sa.String(48), nullable=False, server_default="validating_evidence"
        ),
        sa.Column("progress_percentage", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("evidence_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("insight_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("recommendation_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("gemini_requests_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("model_name", sa.String(80), nullable=True),
        sa.Column("prompt_version", sa.String(32), nullable=True),
        sa.Column("token_usage_json", sa.JSON(), nullable=False),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_intelligence_runs_org_id", "intelligence_runs", ["organization_id"])
    op.create_index(
        "ix_intelligence_runs_org_created", "intelligence_runs", ["organization_id", "created_at"]
    )

    op.create_table(
        "intelligence_insights",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "intelligence_run_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("intelligence_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "market_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organization_markets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "competitor_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("competitors.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "product_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("normalized_products.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("insight_category", sa.String(48), nullable=False),
        sa.Column("insight_fingerprint", sa.String(64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("insight_title", sa.String(240), nullable=False),
        sa.Column("insight_summary", sa.Text(), nullable=False),
        sa.Column("insight_details_json", sa.JSON(), nullable=False),
        sa.Column("priority", sa.String(24), nullable=False, server_default="medium"),
        sa.Column(
            "evidence_support_level",
            sa.String(32),
            nullable=False,
            server_default="limited_evidence_support",
        ),
        sa.Column("relevance_score", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("analysis_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("analysis_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("model_name", sa.String(80), nullable=True),
        sa.Column("prompt_version", sa.String(32), nullable=True),
        sa.Column("validation_status", sa.String(24), nullable=False, server_default="validated"),
        sa.Column("first_generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id",
            "insight_fingerprint",
            "version",
            name="uq_intelligence_insights_org_fp_ver",
        ),
    )
    op.create_index("ix_intelligence_insights_org_id", "intelligence_insights", ["organization_id"])
    op.create_index(
        "ix_intelligence_insights_org_cat",
        "intelligence_insights",
        ["organization_id", "insight_category"],
    )
    op.create_index(
        "ix_intelligence_insights_run_id", "intelligence_insights", ["intelligence_run_id"]
    )

    op.create_table(
        "insight_evidence",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "insight_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("intelligence_insights.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "observation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("raw_observations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "detected_change_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("detected_changes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "source_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("data_sources.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("source_url", sa.String(1024), nullable=False),
        sa.Column("evidence_type", sa.String(48), nullable=False, server_default="observation"),
        sa.Column("supported_claim", sa.Text(), nullable=False, server_default=""),
        sa.Column("evidence_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_insight_evidence_org_id", "insight_evidence", ["organization_id"])
    op.create_index("ix_insight_evidence_insight_id", "insight_evidence", ["insight_id"])

    op.create_table(
        "market_trends",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "market_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organization_markets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "intelligence_run_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("intelligence_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("trend_title", sa.String(240), nullable=False),
        sa.Column("category", sa.String(120), nullable=False),
        sa.Column("trend_classification", sa.String(32), nullable=False, server_default="uncertain"),
        sa.Column("trend_summary", sa.Text(), nullable=False),
        sa.Column("trend_metrics_json", sa.JSON(), nullable=False),
        sa.Column("relevance_score", sa.Integer(), nullable=False, server_default="50"),
        sa.Column(
            "evidence_support_level",
            sa.String(32),
            nullable=False,
            server_default="limited_evidence_support",
        ),
        sa.Column("analysis_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("analysis_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_market_trends_org_id", "market_trends", ["organization_id"])
    op.create_index("ix_market_trends_run_id", "market_trends", ["intelligence_run_id"])

    op.create_table(
        "sentiment_analyses",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "competitor_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("competitors.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "product_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("normalized_products.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "intelligence_run_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("intelligence_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("data_sources.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("review_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("positive_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("neutral_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("negative_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("complaint_categories_json", sa.JSON(), nullable=False),
        sa.Column("recurring_pain_points_json", sa.JSON(), nullable=False),
        sa.Column("limitations_json", sa.JSON(), nullable=False),
        sa.Column("analysis_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("analysis_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_sentiment_analyses_org_id", "sentiment_analyses", ["organization_id"])
    op.create_index("ix_sentiment_analyses_run_id", "sentiment_analyses", ["intelligence_run_id"])

    op.create_table(
        "product_opportunities",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "market_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organization_markets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "intelligence_run_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("intelligence_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("opportunity_fingerprint", sa.String(64), nullable=False),
        sa.Column("opportunity_title", sa.String(240), nullable=False),
        sa.Column("opportunity_type", sa.String(48), nullable=False),
        sa.Column("opportunity_description", sa.Text(), nullable=False),
        sa.Column("customer_problem", sa.Text(), nullable=False, server_default=""),
        sa.Column("competitor_gap", sa.Text(), nullable=False, server_default=""),
        sa.Column("suggested_solution", sa.Text(), nullable=False, server_default=""),
        sa.Column("score_breakdown_json", sa.JSON(), nullable=False),
        sa.Column("opportunity_score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "opportunity_classification",
            sa.String(32),
            nullable=False,
            server_default="exploratory_opportunity",
        ),
        sa.Column("priority", sa.String(24), nullable=False, server_default="medium"),
        sa.Column("supporting_evidence_json", sa.JSON(), nullable=False),
        sa.Column("risks_json", sa.JSON(), nullable=False),
        sa.Column("limitations_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="new"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id",
            "opportunity_fingerprint",
            name="uq_product_opportunities_org_fp",
        ),
    )
    op.create_index("ix_product_opportunities_org_id", "product_opportunities", ["organization_id"])
    op.create_index(
        "ix_product_opportunities_run_id", "product_opportunities", ["intelligence_run_id"]
    )

    op.create_table(
        "strategic_recommendations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "intelligence_run_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("intelligence_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("recommendation_fingerprint", sa.String(64), nullable=False),
        sa.Column("recommendation_title", sa.String(240), nullable=False),
        sa.Column("recommendation_description", sa.Text(), nullable=False),
        sa.Column("recommendation_category", sa.String(48), nullable=False),
        sa.Column(
            "business_objective",
            sa.String(160),
            nullable=False,
            server_default="monitor_competitors",
        ),
        sa.Column("supporting_insight_ids_json", sa.JSON(), nullable=False),
        sa.Column("suggested_actions_json", sa.JSON(), nullable=False),
        sa.Column("potential_risks_json", sa.JSON(), nullable=False),
        sa.Column("limitations_json", sa.JSON(), nullable=False),
        sa.Column("priority", sa.String(24), nullable=False, server_default="medium"),
        sa.Column(
            "evidence_support_level",
            sa.String(32),
            nullable=False,
            server_default="limited_evidence_support",
        ),
        sa.Column("status", sa.String(24), nullable=False, server_default="new"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id",
            "recommendation_fingerprint",
            name="uq_strategic_recommendations_org_fp",
        ),
    )
    op.create_index(
        "ix_strategic_recommendations_org_id", "strategic_recommendations", ["organization_id"]
    )
    op.create_index(
        "ix_strategic_recommendations_run_id",
        "strategic_recommendations",
        ["intelligence_run_id"],
    )


def downgrade() -> None:
    op.drop_table("strategic_recommendations")
    op.drop_table("product_opportunities")
    op.drop_table("sentiment_analyses")
    op.drop_table("market_trends")
    op.drop_table("insight_evidence")
    op.drop_table("intelligence_insights")
    op.drop_table("intelligence_runs")
