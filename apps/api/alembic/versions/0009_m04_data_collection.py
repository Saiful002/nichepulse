"""Add SignalIntel Milestone 04 Data Collection & Intelligence Engine tables.

Revision ID: 0009_m04_data_collection
Revises: 0008_m03e_rls_and_grants
Create Date: 2026-12-29 05:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_m04_data_collection"
down_revision: str | Sequence[str] | None = "0008_m03e_rls_and_grants"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "collection_jobs",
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
            sa.ForeignKey("competitors.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("data_sources.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "source_subscription_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("source_subscriptions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "requested_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("job_type", sa.String(24), nullable=False, server_default="manual"),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column(
            "current_stage",
            sa.String(48),
            nullable=False,
            server_default="validating_governance",
        ),
        sa.Column("progress_percentage", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pages_discovered", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pages_processed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_resources", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("observations_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("changes_detected", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_collection_jobs_org_id", "collection_jobs", ["organization_id"])
    op.create_index(
        "ix_collection_jobs_org_comp", "collection_jobs", ["organization_id", "competitor_id"]
    )
    op.create_index(
        "ix_collection_jobs_org_created", "collection_jobs", ["organization_id", "created_at"]
    )
    op.create_index(
        "uq_collection_jobs_active_per_org_source",
        "collection_jobs",
        ["organization_id", "competitor_id", "source_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
        sqlite_where=sa.text("status IN ('queued', 'running')"),
    )

    op.create_table(
        "raw_observations",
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
            sa.ForeignKey("competitors.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("data_sources.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "collection_job_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("collection_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("resource_url", sa.String(1024), nullable=False),
        sa.Column("resource_type", sa.String(32), nullable=False, server_default="webpage"),
        sa.Column("adapter_name", sa.String(48), nullable=False, server_default="website_adapter"),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("content_type", sa.String(128), nullable=True),
        sa.Column("etag", sa.String(255), nullable=True),
        sa.Column("last_modified", sa.String(128), nullable=True),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("raw_payload_location", sa.String(512), nullable=True),
        sa.Column("raw_excerpt", sa.Text(), nullable=False, server_default=""),
        sa.Column("raw_metadata_json", sa.JSON(), nullable=False),
        sa.Column("extraction_status", sa.String(32), nullable=False, server_default="succeeded"),
        sa.Column("data_quality_status", sa.String(24), nullable=False, server_default="valid"),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_raw_observations_org_id", "raw_observations", ["organization_id"])
    op.create_index("ix_raw_observations_job_id", "raw_observations", ["collection_job_id"])
    op.create_index(
        "ix_raw_observations_org_url_hash",
        "raw_observations",
        ["organization_id", "resource_url", "content_hash"],
    )

    op.create_table(
        "normalized_products",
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
            sa.ForeignKey("competitors.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("data_sources.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("entity_type", sa.String(24), nullable=False, server_default="product"),
        sa.Column("external_product_id", sa.String(160), nullable=True),
        sa.Column("product_name", sa.String(240), nullable=False),
        sa.Column("normalized_product_name", sa.String(240), nullable=False),
        sa.Column("product_url", sa.String(1024), nullable=False),
        sa.Column("product_category", sa.String(160), nullable=True),
        sa.Column("brand_name", sa.String(160), nullable=True),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("sku", sa.String(120), nullable=True),
        sa.Column("image_url", sa.String(1024), nullable=True),
        sa.Column("availability_status", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("current_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("original_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("currency", sa.String(3), nullable=True),
        sa.Column("is_on_sale", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("promo_text", sa.String(512), nullable=True),
        sa.Column("is_removed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("consecutive_missing_runs", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("data_quality_status", sa.String(24), nullable=False, server_default="valid"),
        sa.Column("first_observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("current_snapshot_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id",
            "competitor_id",
            "source_id",
            "product_url",
            name="uq_normalized_products_org_comp_src_url",
        ),
    )
    op.create_index("ix_normalized_products_org_id", "normalized_products", ["organization_id"])
    op.create_index(
        "ix_normalized_products_org_comp",
        "normalized_products",
        ["organization_id", "competitor_id"],
    )

    op.create_table(
        "product_variants",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("normalized_products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("external_variant_id", sa.String(160), nullable=True),
        sa.Column("variant_name", sa.String(200), nullable=False),
        sa.Column("sku", sa.String(120), nullable=True),
        sa.Column("current_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("currency", sa.String(3), nullable=True),
        sa.Column("availability_status", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("attributes_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_product_variants_org_id", "product_variants", ["organization_id"])
    op.create_index("ix_product_variants_product_id", "product_variants", ["product_id"])

    op.create_table(
        "product_snapshots",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("normalized_products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "observation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("raw_observations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("product_name", sa.String(240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("product_category", sa.String(160), nullable=True),
        sa.Column("availability_status", sa.String(32), nullable=False),
        sa.Column("promo_text", sa.String(512), nullable=True),
        sa.Column("product_url", sa.String(1024), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_product_snapshots_org_id", "product_snapshots", ["organization_id"])
    op.create_index(
        "ix_product_snapshots_product_obs", "product_snapshots", ["product_id", "observed_at"]
    )

    op.create_table(
        "price_snapshots",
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
            sa.ForeignKey("competitors.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("normalized_products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "variant_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("product_variants.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "source_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("data_sources.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "observation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("raw_observations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("original_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("current_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("discount_percentage", sa.Numeric(6, 2), nullable=True),
        sa.Column("is_on_sale", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("availability_status", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_price_snapshots_org_id", "price_snapshots", ["organization_id"])
    op.create_index(
        "ix_price_snapshots_product_time", "price_snapshots", ["product_id", "observed_at"]
    )
    op.create_index(
        "ix_price_snapshots_org_comp", "price_snapshots", ["organization_id", "competitor_id"]
    )

    op.create_table(
        "detected_changes",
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
            sa.ForeignKey("competitors.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("data_sources.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "collection_job_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("collection_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("normalized_products.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("event_type", sa.String(48), nullable=False),
        sa.Column("event_fingerprint", sa.String(64), nullable=False),
        sa.Column("resource_url", sa.String(1024), nullable=False),
        sa.Column("previous_value_json", sa.JSON(), nullable=False),
        sa.Column("current_value_json", sa.JSON(), nullable=False),
        sa.Column("change_summary", sa.Text(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "previous_observation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("raw_observations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "current_observation_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("raw_observations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("verification_status", sa.String(24), nullable=False, server_default="verified"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id",
            "event_fingerprint",
            name="uq_detected_changes_org_fingerprint",
        ),
    )
    op.create_index("ix_detected_changes_org_id", "detected_changes", ["organization_id"])
    op.create_index(
        "ix_detected_changes_org_comp_type",
        "detected_changes",
        ["organization_id", "competitor_id", "event_type"],
    )
    op.create_index(
        "ix_detected_changes_observed_at", "detected_changes", ["organization_id", "observed_at"]
    )

    op.create_table(
        "change_intelligence_records",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "detected_change_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("detected_changes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("business_interpretation", sa.Text(), nullable=False),
        sa.Column("potential_market_implication", sa.Text(), nullable=False),
        sa.Column("supporting_observation_ids_json", sa.JSON(), nullable=False),
        sa.Column("limitations_json", sa.JSON(), nullable=False),
        sa.Column(
            "requires_human_review", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("model_name", sa.String(80), nullable=False),
        sa.Column("prompt_version", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("detected_change_id", name="uq_change_intelligence_change_id"),
    )
    op.create_index(
        "ix_change_intelligence_org_id", "change_intelligence_records", ["organization_id"]
    )


def downgrade() -> None:
    op.drop_table("change_intelligence_records")
    op.drop_table("detected_changes")
    op.drop_table("price_snapshots")
    op.drop_table("product_snapshots")
    op.drop_table("product_variants")
    op.drop_table("normalized_products")
    op.drop_table("raw_observations")
    op.drop_table("collection_jobs")
