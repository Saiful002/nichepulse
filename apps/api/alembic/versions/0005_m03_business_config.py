"""Create Milestone 03 industry, brand, business config, competitor, source, and onboarding tables.

Revision ID: 0005_m03_business_config
Revises: 0004_oauth_accounts
Create Date: 2026-12-28 08:20:00+00:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0005_m03_business_config"
down_revision: str | Sequence[str] | None = "0004_oauth_accounts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "industries",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("parent_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("slug", sa.String(length=140), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("hierarchy_level", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="active", nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("hierarchy_level BETWEEN 1 AND 3", name="ck_industries_hierarchy_level"),
        sa.CheckConstraint("parent_id IS NULL OR parent_id <> id", name="ck_industries_no_self_parent"),
        sa.ForeignKeyConstraint(["parent_id"], ["industries.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_industries")),
        sa.UniqueConstraint("slug", name=op.f("uq_industries_slug")),
    )
    op.create_index("ix_industries_parent_id", "industries", ["parent_id"], unique=False)
    op.create_index("ix_industries_slug", "industries", ["slug"], unique=True)
    op.create_index("ix_industries_status", "industries", ["status"], unique=False)

    op.create_table(
        "brands",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("normalized_name", sa.String(length=160), nullable=False),
        sa.Column("slug", sa.String(length=140), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("official_website_url", sa.String(length=512), nullable=True),
        sa.Column("primary_domain", sa.String(length=255), nullable=True),
        sa.Column("headquarters_country_code", sa.String(length=2), nullable=True),
        sa.Column("logo_url", sa.String(length=512), nullable=True),
        sa.Column("status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("verification_status", sa.String(length=32), server_default="unverified", nullable=False),
        sa.Column("merged_into_brand_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("merged_into_brand_id IS NULL OR merged_into_brand_id <> id", name="ck_brands_no_self_merge"),
        sa.ForeignKeyConstraint(["merged_into_brand_id"], ["brands.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_brands")),
        sa.UniqueConstraint("slug", name=op.f("uq_brands_slug")),
    )
    op.create_index("ix_brands_normalized_name", "brands", ["normalized_name"], unique=False)
    op.create_index("ix_brands_primary_domain", "brands", ["primary_domain"], unique=False)
    op.create_index("ix_brands_status", "brands", ["status"], unique=False)

    op.create_table(
        "brand_industries",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("brand_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("industry_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("is_primary", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["brand_id"], ["brands.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["industry_id"], ["industries.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_brand_industries")),
        sa.UniqueConstraint("brand_id", "industry_id", name="uq_brand_industries_pair"),
    )
    op.create_index("ix_brand_industries_industry_id", "brand_industries", ["industry_id"], unique=False)

    op.create_table(
        "brand_aliases",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("brand_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("alias", sa.String(length=160), nullable=False),
        sa.Column("normalized_alias", sa.String(length=160), nullable=False),
        sa.Column("alias_type", sa.String(length=40), server_default="alternative", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["brand_id"], ["brands.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_brand_aliases")),
        sa.UniqueConstraint("brand_id", "normalized_alias", name="uq_brand_aliases_brand_alias"),
    )
    op.create_index("ix_brand_aliases_normalized_alias", "brand_aliases", ["normalized_alias"], unique=False)

    op.create_table(
        "brand_domains",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("brand_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("domain_type", sa.String(length=40), server_default="official_website", nullable=False),
        sa.Column("market_country_code", sa.String(length=2), nullable=True),
        sa.Column("verification_status", sa.String(length=32), server_default="unverified", nullable=False),
        sa.Column("is_primary", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["brand_id"], ["brands.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_brand_domains")),
        sa.UniqueConstraint("brand_id", "domain", name="uq_brand_domains_brand_domain"),
    )
    op.create_index("ix_brand_domains_domain", "brand_domains", ["domain"], unique=False)

    op.create_table(
        "intelligence_categories",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("category_kind", sa.String(length=32), server_default="collected", nullable=False),
        sa.Column("status", sa.String(length=32), server_default="active", nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_intelligence_categories")),
        sa.UniqueConstraint("code", name=op.f("uq_intelligence_categories_code")),
    )

    op.create_table(
        "business_profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("business_name", sa.String(length=160), nullable=False),
        sa.Column("business_description", sa.Text(), server_default="", nullable=False),
        sa.Column("website_url", sa.String(length=512), nullable=True),
        sa.Column("primary_industry_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("business_model", sa.String(length=40), server_default="dtc_ecommerce", nullable=False),
        sa.Column("company_size_range", sa.String(length=40), server_default="1-10", nullable=False),
        sa.Column("revenue_range", sa.String(length=64), nullable=True),
        sa.Column("primary_market_country_code", sa.String(length=2), server_default="US", nullable=False),
        sa.Column("target_customer_description", sa.Text(), server_default="", nullable=False),
        sa.Column("primary_business_goal", sa.String(length=120), server_default="monitor_competitors", nullable=False),
        sa.Column("business_objectives_json", sa.JSON(), nullable=False),
        sa.Column("onboarding_status", sa.String(length=32), server_default="in_progress", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["primary_industry_id"], ["industries.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_business_profiles")),
        sa.UniqueConstraint("organization_id", name=op.f("uq_business_profiles_organization_id")),
    )
    op.create_index("ix_business_profiles_organization_id", "business_profiles", ["organization_id"], unique=True)

    op.create_table(
        "organization_brands",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("brand_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("brand_name", sa.String(length=160), nullable=False),
        sa.Column("website_url", sa.String(length=512), nullable=True),
        sa.Column("association_status", sa.String(length=32), server_default="private", nullable=False),
        sa.Column("is_primary", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["brand_id"], ["brands.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization_brands")),
    )
    op.create_index("ix_organization_brands_organization_id", "organization_brands", ["organization_id"], unique=False)
    op.create_index(
        "uq_org_brands_single_primary",
        "organization_brands",
        ["organization_id"],
        unique=True,
        postgresql_where=sa.text("is_primary = true AND association_status <> 'archived'"),
    )

    op.create_table(
        "organization_markets",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("region_code", sa.String(length=32), nullable=True),
        sa.Column("language_code", sa.String(length=16), server_default="en-US", nullable=False),
        sa.Column("currency_code", sa.String(length=3), server_default="USD", nullable=False),
        sa.Column("timezone", sa.String(length=64), server_default="America/New_York", nullable=False),
        sa.Column("is_primary", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="active", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization_markets")),
        sa.UniqueConstraint("organization_id", "country_code", "language_code", "currency_code", name="uq_org_markets_tuple"),
    )
    op.create_index("ix_organization_markets_organization_id", "organization_markets", ["organization_id"], unique=False)
    op.create_index(
        "uq_org_markets_single_primary",
        "organization_markets",
        ["organization_id"],
        unique=True,
        postgresql_where=sa.text("is_primary = true AND status = 'active'"),
    )

    op.create_table(
        "competitors",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("brand_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("organization_market_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("custom_brand_name", sa.String(length=160), nullable=True),
        sa.Column("custom_website_url", sa.String(length=512), nullable=True),
        sa.Column("competitor_type", sa.String(length=32), server_default="direct", nullable=False),
        sa.Column("priority", sa.String(length=16), server_default="medium", nullable=False),
        sa.Column("tracking_status", sa.String(length=32), server_default="configured", nullable=False),
        sa.Column("private_notes", sa.Text(), server_default="", nullable=False),
        sa.Column("added_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["added_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["brand_id"], ["brands.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_market_id"], ["organization_markets.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_competitors")),
    )
    op.create_index("ix_competitors_organization_id", "competitors", ["organization_id"], unique=False)
    op.create_index("ix_competitors_brand_id", "competitors", ["brand_id"], unique=False)
    op.create_index("ix_competitors_market_id", "competitors", ["organization_market_id"], unique=False)
    op.create_index(
        "uq_competitors_active_brand_market",
        "competitors",
        ["organization_id", "brand_id", "organization_market_id"],
        unique=True,
        postgresql_where=sa.text("brand_id IS NOT NULL AND tracking_status <> 'archived'"),
    )

    op.create_table(
        "monitoring_preferences",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("intelligence_category_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("desired_frequency", sa.String(length=24), server_default="weekly", nullable=False),
        sa.Column("importance", sa.String(length=16), server_default="medium", nullable=False),
        sa.Column("notification_preference", sa.String(length=32), server_default="weekly_digest", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["intelligence_category_id"], ["intelligence_categories.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_monitoring_preferences")),
        sa.UniqueConstraint("organization_id", "intelligence_category_id", name="uq_monitoring_prefs_org_category"),
    )
    op.create_index("ix_monitoring_preferences_organization_id", "monitoring_preferences", ["organization_id"], unique=False)

    op.create_table(
        "competitor_monitoring_overrides",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("competitor_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("intelligence_category_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("desired_frequency", sa.String(length=24), server_default="weekly", nullable=False),
        sa.Column("importance", sa.String(length=16), server_default="medium", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["competitor_id"], ["competitors.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["intelligence_category_id"], ["intelligence_categories.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_competitor_monitoring_overrides")),
        sa.UniqueConstraint("organization_id", "competitor_id", "intelligence_category_id", name="uq_competitor_override_org_comp_cat"),
    )
    op.create_index("ix_comp_monitoring_overrides_org_id", "competitor_monitoring_overrides", ["organization_id"], unique=False)
    op.create_index("ix_comp_monitoring_overrides_comp_id", "competitor_monitoring_overrides", ["competitor_id"], unique=False)

    op.create_table(
        "data_sources",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("brand_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("source_name", sa.String(length=160), nullable=False),
        sa.Column("source_type", sa.String(length=48), nullable=False),
        sa.Column("canonical_url", sa.String(length=1024), nullable=False),
        sa.Column("normalized_url", sa.String(length=1024), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("market_country_code", sa.String(length=2), nullable=True),
        sa.Column("language_code", sa.String(length=16), nullable=True),
        sa.Column("currency_code", sa.String(length=3), nullable=True),
        sa.Column("collection_method", sa.String(length=40), server_default="not_configured", nullable=False),
        sa.Column("verification_status", sa.String(length=32), server_default="unverified", nullable=False),
        sa.Column("lifecycle_status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["brand_id"], ["brands.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_data_sources")),
    )
    op.create_index("ix_data_sources_brand_id", "data_sources", ["brand_id"], unique=False)
    op.create_index("ix_data_sources_domain", "data_sources", ["domain"], unique=False)
    op.create_index("ix_data_sources_lifecycle_status", "data_sources", ["lifecycle_status"], unique=False)

    op.create_table(
        "source_policies",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("data_source_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("access_policy_status", sa.String(length=32), server_default="unknown", nullable=False),
        sa.Column("robots_status", sa.String(length=32), server_default="unknown", nullable=False),
        sa.Column("terms_review_status", sa.String(length=32), server_default="unknown", nullable=False),
        sa.Column("license_status", sa.String(length=32), server_default="unknown", nullable=False),
        sa.Column("allowed_collection_methods_json", sa.JSON(), nullable=False),
        sa.Column("permitted_data_categories_json", sa.JSON(), nullable=False),
        sa.Column("reuse_scope", sa.String(length=40), server_default="unknown", nullable=False),
        sa.Column("policy_reference_url", sa.String(length=512), nullable=True),
        sa.Column("reviewed_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_notes", sa.Text(), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["data_source_id"], ["data_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_source_policies")),
        sa.UniqueConstraint("data_source_id", "policy_version", name="uq_source_policies_version"),
    )
    op.create_index("ix_source_policies_data_source_id", "source_policies", ["data_source_id"], unique=False)

    op.create_table(
        "source_subscriptions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("competitor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("data_source_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organization_market_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("desired_frequency", sa.String(length=24), server_default="weekly", nullable=False),
        sa.Column("configuration_status", sa.String(length=32), server_default="configured", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["competitor_id"], ["competitors.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["data_source_id"], ["data_sources.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_market_id"], ["organization_markets.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_source_subscriptions")),
        sa.UniqueConstraint("organization_id", "data_source_id", "organization_market_id", name="uq_source_sub_org_source_market"),
    )
    op.create_index("ix_source_subscriptions_organization_id", "source_subscriptions", ["organization_id"], unique=False)
    op.create_index("ix_source_subscriptions_competitor_id", "source_subscriptions", ["competitor_id"], unique=False)

    op.create_table(
        "review_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("requested_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("request_type", sa.String(length=40), nullable=False),
        sa.Column("target_resource_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("submitted_payload_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("reviewed_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("reviewer_notes", sa.Text(), server_default="", nullable=False),
        sa.Column("resolved_resource_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_review_requests")),
    )
    op.create_index("ix_review_requests_organization_id", "review_requests", ["organization_id"], unique=False)
    op.create_index("ix_review_requests_status", "review_requests", ["status"], unique=False)

    op.create_table(
        "onboarding_progress",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("current_step", sa.String(length=48), server_default="business_info", nullable=False),
        sa.Column("completed_steps_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="not_started", nullable=False),
        sa.Column("configuration_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_onboarding_progress")),
        sa.UniqueConstraint("organization_id", name=op.f("uq_onboarding_progress_organization_id")),
    )
    op.create_index("ix_onboarding_progress_organization_id", "onboarding_progress", ["organization_id"], unique=True)


def downgrade() -> None:
    for tbl in (
        "onboarding_progress",
        "review_requests",
        "source_subscriptions",
        "source_policies",
        "data_sources",
        "competitor_monitoring_overrides",
        "monitoring_preferences",
        "competitors",
        "organization_markets",
        "organization_brands",
        "business_profiles",
        "intelligence_categories",
        "brand_domains",
        "brand_aliases",
        "brand_industries",
        "brands",
        "industries",
    ):
        op.drop_table(tbl)
