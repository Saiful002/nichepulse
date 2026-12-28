"""SQLAlchemy models for AI-Powered Automatic Competitor Discovery (M03 Extension)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class BusinessWebsiteAnalysis(Base):
    """Tenant-isolated cached business understanding derived from permitted website retrieval."""

    __tablename__ = "business_website_analyses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    business_profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    website_url: Mapped[str] = mapped_column(String(512), nullable=False)
    normalized_domain: Mapped[str] = mapped_column(String(255), nullable=False)
    analysis_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="completed", server_default="completed"
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    business_profile_version: Mapped[str] = mapped_column(String(64), nullable=False)
    market_context_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    extracted_business_profile_json: Mapped[dict] = mapped_column(
        JSON, nullable=False, default=dict
    )
    source_evidence_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    analyzed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        Index("ix_business_website_analyses_org_id", "organization_id"),
        Index(
            "ix_business_website_analyses_cache_lookup",
            "organization_id",
            "business_profile_id",
            "normalized_domain",
            "market_context_hash",
        ),
    )


class CompetitorDiscoveryJob(Base):
    """Durable asynchronous competitor discovery job state per workspace."""

    __tablename__ = "competitor_discovery_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    business_profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    organization_market_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_markets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    business_analysis_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_website_analyses.id", ondelete="SET NULL"),
        nullable=True,
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    configuration_snapshot_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="queued", server_default="queued"
    )
    current_stage: Mapped[str] = mapped_column(
        String(48),
        nullable=False,
        default="validating_configuration",
        server_default="validating_configuration",
    )
    progress_percentage: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    requested_competitor_count: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    effective_competitor_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    candidate_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    validated_candidate_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    added_competitor_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    skipped_candidate_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    model_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        Index("ix_competitor_discovery_jobs_org_id", "organization_id"),
        Index("ix_competitor_discovery_jobs_org_created", "organization_id", "created_at"),
        Index(
            "uq_competitor_discovery_jobs_one_active_per_org",
            "organization_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
            sqlite_where=text("status IN ('queued', 'running')"),
        ),
        Index(
            "uq_competitor_discovery_jobs_org_idempotency",
            "organization_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
            sqlite_where=text("idempotency_key IS NOT NULL"),
        ),
    )


class CompetitorDiscoveryCandidate(Base):
    """Evaluated competitor candidate discovered during a job."""

    __tablename__ = "competitor_discovery_candidates"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    discovery_job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("competitor_discovery_jobs.id", ondelete="CASCADE"),
        nullable=False,
    )
    existing_brand_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("brands.id", ondelete="SET NULL"),
        nullable=True,
    )
    brand_name: Mapped[str] = mapped_column(String(160), nullable=False)
    official_website_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    normalized_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    business_description: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    primary_industry: Mapped[str | None] = mapped_column(String(120), nullable=True)
    primary_niche: Mapped[str | None] = mapped_column(String(120), nullable=True)
    target_markets_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    business_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    product_categories_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    competitor_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="direct", server_default="direct"
    )
    score_breakdown_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    relevance_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    relevance_classification: Mapped[str | None] = mapped_column(String(32), nullable=True)
    discovery_reason: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    validation_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", server_default="pending"
    )
    selection_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="discovered", server_default="discovered"
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        Index("ix_discovery_candidates_org_id", "organization_id"),
        Index("ix_discovery_candidates_job_id", "discovery_job_id"),
    )


class CompetitorDiscoveryEvidence(Base):
    """Evidence and grounding citations stored separately from AI reasoning."""

    __tablename__ = "competitor_discovery_evidence"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    discovery_job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("competitor_discovery_jobs.id", ondelete="CASCADE"),
        nullable=False,
    )
    candidate_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("competitor_discovery_candidates.id", ondelete="CASCADE"),
        nullable=True,
    )
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    source_title: Mapped[str] = mapped_column(
        String(300), nullable=False, default="", server_default=""
    )
    evidence_type: Mapped[str] = mapped_column(
        String(48), nullable=False, default="search_grounding", server_default="search_grounding"
    )
    supported_claim: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    short_evidence_summary: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    retrieval_method: Mapped[str] = mapped_column(
        String(48), nullable=False, default="gemini_search_grounding"
    )
    grounding_reference: Mapped[str | None] = mapped_column(String(512), nullable=True)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    validation_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="verified", server_default="verified"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    __table_args__ = (
        Index("ix_discovery_evidence_org_id", "organization_id"),
        Index("ix_discovery_evidence_job_id", "discovery_job_id"),
        Index("ix_discovery_evidence_candidate_id", "candidate_id"),
    )


class AIUsageLog(Base):
    """Per-request Gemini API usage tracking (never fabricates tokens or costs)."""

    __tablename__ = "ai_usage_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    discovery_job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("competitor_discovery_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    ai_operation: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    search_grounding_used: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    search_grounding_queries: Mapped[int | None] = mapped_column(Integer, nullable=True)
    request_duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    request_status: Mapped[str] = mapped_column(String(32), nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    estimated_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    __table_args__ = (
        Index("ix_ai_usage_logs_org_id", "organization_id"),
        Index("ix_ai_usage_logs_job_id", "discovery_job_id"),
    )
