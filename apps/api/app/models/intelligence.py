"""SQLAlchemy 2.x models for SignalIntel Milestone 05 Market Intelligence & Insights Engine."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class IntelligenceRun(Base):
    """Durable asynchronous market intelligence analysis run per workspace (M05.08, M05.61)."""

    __tablename__ = "intelligence_runs"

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
    market_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_markets.id", ondelete="SET NULL"),
        nullable=True,
    )
    run_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="full_analysis", server_default="full_analysis"
    )
    analysis_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    analysis_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    selected_competitor_ids_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    selected_categories_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    data_coverage_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    warnings_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="queued", server_default="queued"
    )
    current_stage: Mapped[str] = mapped_column(
        String(48),
        nullable=False,
        default="validating_evidence",
        server_default="validating_evidence",
    )
    progress_percentage: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    evidence_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    insight_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    recommendation_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    gemini_requests_used: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    model_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    token_usage_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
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
        Index("ix_intelligence_runs_org_id", "organization_id"),
        Index("ix_intelligence_runs_org_created", "organization_id", "created_at"),
    )


class IntelligenceInsight(Base):
    """Evidence-backed, deduplicated market intelligence insight (M05.62)."""

    __tablename__ = "intelligence_insights"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    intelligence_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("intelligence_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    market_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_markets.id", ondelete="SET NULL"),
        nullable=True,
    )
    competitor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("competitors.id", ondelete="SET NULL"),
        nullable=True,
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("normalized_products.id", ondelete="SET NULL"),
        nullable=True,
    )
    insight_category: Mapped[str] = mapped_column(String(48), nullable=False)
    insight_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    insight_title: Mapped[str] = mapped_column(String(240), nullable=False)
    insight_summary: Mapped[str] = mapped_column(Text, nullable=False)
    insight_details_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    priority: Mapped[str] = mapped_column(
        String(24), nullable=False, default="medium", server_default="medium"
    )
    evidence_support_level: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="limited_evidence_support",
        server_default="limited_evidence_support",
    )
    relevance_score: Mapped[int] = mapped_column(
        Integer, nullable=False, default=50, server_default="50"
    )
    analysis_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    analysis_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    model_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    validation_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="validated", server_default="validated"
    )
    first_generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    last_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "insight_fingerprint",
            "version",
            name="uq_intelligence_insights_org_fp_ver",
        ),
        Index("ix_intelligence_insights_org_id", "organization_id"),
        Index("ix_intelligence_insights_org_cat", "organization_id", "insight_category"),
        Index("ix_intelligence_insights_run_id", "intelligence_run_id"),
    )


class InsightEvidence(Base):
    """Traceable link between an IntelligenceInsight and real Milestone 04 observations (M05.63)."""

    __tablename__ = "insight_evidence"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    insight_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("intelligence_insights.id", ondelete="CASCADE"),
        nullable=False,
    )
    observation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("raw_observations.id", ondelete="SET NULL"),
        nullable=True,
    )
    detected_change_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("detected_changes.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("data_sources.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    evidence_type: Mapped[str] = mapped_column(
        String(48), nullable=False, default="observation", server_default="observation"
    )
    supported_claim: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    evidence_summary: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    __table_args__ = (
        Index("ix_insight_evidence_org_id", "organization_id"),
        Index("ix_insight_evidence_insight_id", "insight_id"),
    )


class MarketTrend(Base):
    """Structured market trend record derived from comparable M04 observation windows (M05.64)."""

    __tablename__ = "market_trends"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    market_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_markets.id", ondelete="SET NULL"),
        nullable=True,
    )
    intelligence_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("intelligence_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    trend_title: Mapped[str] = mapped_column(String(240), nullable=False)
    category: Mapped[str] = mapped_column(String(120), nullable=False)
    trend_classification: Mapped[str] = mapped_column(
        String(32), nullable=False, default="uncertain", server_default="uncertain"
    )
    trend_summary: Mapped[str] = mapped_column(Text, nullable=False)
    trend_metrics_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    relevance_score: Mapped[int] = mapped_column(
        Integer, nullable=False, default=50, server_default="50"
    )
    evidence_support_level: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="limited_evidence_support",
        server_default="limited_evidence_support",
    )
    analysis_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    analysis_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        Index("ix_market_trends_org_id", "organization_id"),
        Index("ix_market_trends_run_id", "intelligence_run_id"),
    )


class SentimentAnalysis(Base):
    """Customer sentiment & complaint cluster summary from authorized review observations (M05.65)."""

    __tablename__ = "sentiment_analyses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    competitor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("competitors.id", ondelete="SET NULL"),
        nullable=True,
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("normalized_products.id", ondelete="SET NULL"),
        nullable=True,
    )
    intelligence_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("intelligence_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("data_sources.id", ondelete="SET NULL"),
        nullable=True,
    )
    review_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    positive_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    neutral_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    negative_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    complaint_categories_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    recurring_pain_points_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    limitations_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    analysis_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    analysis_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    __table_args__ = (
        Index("ix_sentiment_analyses_org_id", "organization_id"),
        Index("ix_sentiment_analyses_run_id", "intelligence_run_id"),
    )


class ProductOpportunity(Base):
    """Evidence-backed product or positioning opportunity with deterministic score (M05.66)."""

    __tablename__ = "product_opportunities"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    market_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_markets.id", ondelete="SET NULL"),
        nullable=True,
    )
    intelligence_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("intelligence_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    opportunity_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    opportunity_title: Mapped[str] = mapped_column(String(240), nullable=False)
    opportunity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    opportunity_description: Mapped[str] = mapped_column(Text, nullable=False)
    customer_problem: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    competitor_gap: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    suggested_solution: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    score_breakdown_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    opportunity_score: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    opportunity_classification: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="exploratory_opportunity",
        server_default="exploratory_opportunity",
    )
    priority: Mapped[str] = mapped_column(
        String(24), nullable=False, default="medium", server_default="medium"
    )
    supporting_evidence_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    risks_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    limitations_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="new", server_default="new"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "opportunity_fingerprint",
            name="uq_product_opportunities_org_fp",
        ),
        Index("ix_product_opportunities_org_id", "organization_id"),
        Index("ix_product_opportunities_run_id", "intelligence_run_id"),
    )


class StrategicRecommendation(Base):
    """Advisory strategic business recommendation linked to validated insights (M05.67)."""

    __tablename__ = "strategic_recommendations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    intelligence_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("intelligence_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    recommendation_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    recommendation_title: Mapped[str] = mapped_column(String(240), nullable=False)
    recommendation_description: Mapped[str] = mapped_column(Text, nullable=False)
    recommendation_category: Mapped[str] = mapped_column(String(48), nullable=False)
    business_objective: Mapped[str] = mapped_column(
        String(160),
        nullable=False,
        default="monitor_competitors",
        server_default="monitor_competitors",
    )
    supporting_insight_ids_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    suggested_actions_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    potential_risks_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    limitations_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    priority: Mapped[str] = mapped_column(
        String(24), nullable=False, default="medium", server_default="medium"
    )
    evidence_support_level: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="limited_evidence_support",
        server_default="limited_evidence_support",
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="new", server_default="new"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "recommendation_fingerprint",
            name="uq_strategic_recommendations_org_fp",
        ),
        Index("ix_strategic_recommendations_org_id", "organization_id"),
        Index("ix_strategic_recommendations_run_id", "intelligence_run_id"),
    )
