"""Tenant-owned competitor tracking relationship SQLAlchemy model."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Competitor(Base):
    """Tenant-specific competitor tracking record linking either an approved or private brand."""

    __tablename__ = "competitors"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    brand_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("brands.id", ondelete="SET NULL"),
        nullable=True,
    )
    organization_market_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organization_markets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    custom_brand_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    custom_website_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    competitor_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="direct", server_default="direct"
    )
    priority: Mapped[str] = mapped_column(
        String(16), nullable=False, default="medium", server_default="medium"
    )
    tracking_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="configured", server_default="configured"
    )
    private_notes: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    addition_method: Mapped[str] = mapped_column(
        String(32), nullable=False, default="manual", server_default="manual"
    )
    discovery_job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("competitor_discovery_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    discovery_candidate_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("competitor_discovery_candidates.id", ondelete="SET NULL"),
        nullable=True,
    )
    relevance_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    relevance_classification: Mapped[str | None] = mapped_column(String(32), nullable=True)
    discovery_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    discovered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    discovery_metadata_version: Mapped[str | None] = mapped_column(String(16), nullable=True)
    added_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_competitors_organization_id", "organization_id"),
        Index("ix_competitors_brand_id", "brand_id"),
        Index("ix_competitors_market_id", "organization_market_id"),
        Index(
            "uq_competitors_active_brand_market",
            "organization_id",
            "brand_id",
            "organization_market_id",
            unique=True,
            postgresql_where=text("brand_id IS NOT NULL AND tracking_status <> 'archived'"),
            sqlite_where=text("brand_id IS NOT NULL AND tracking_status <> 'archived'"),
        ),
    )
