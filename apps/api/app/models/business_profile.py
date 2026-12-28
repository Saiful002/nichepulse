"""Tenant-owned business profile, own brands, and market configuration models."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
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


class BusinessProfile(Base):
    """Private tenant-owned business profile (one per organization)."""

    __tablename__ = "business_profiles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    business_name: Mapped[str] = mapped_column(String(160), nullable=False)
    business_description: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    website_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    primary_industry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("industries.id", ondelete="RESTRICT"),
        nullable=True,
    )
    business_model: Mapped[str] = mapped_column(
        String(40), nullable=False, default="dtc_ecommerce", server_default="dtc_ecommerce"
    )
    company_size_range: Mapped[str] = mapped_column(
        String(40), nullable=False, default="1-10", server_default="1-10"
    )
    revenue_range: Mapped[str | None] = mapped_column(String(64), nullable=True)
    primary_market_country_code: Mapped[str] = mapped_column(
        String(2), nullable=False, default="US", server_default="US"
    )
    target_customer_description: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    primary_business_goal: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        default="monitor_competitors",
        server_default="monitor_competitors",
    )
    business_objectives_json: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    onboarding_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="in_progress", server_default="in_progress"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        Index("ix_business_profiles_organization_id", "organization_id", unique=True),
    )


class OrganizationBrand(Base):
    """Workspace's own brand(s) — private until explicitly approved in global directory."""

    __tablename__ = "organization_brands"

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
    brand_name: Mapped[str] = mapped_column(String(160), nullable=False)
    website_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    association_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="private", server_default="private"
    )
    is_primary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        Index("ix_organization_brands_organization_id", "organization_id"),
        Index(
            "uq_org_brands_single_primary",
            "organization_id",
            unique=True,
            postgresql_where=text("is_primary = true AND association_status <> 'archived'"),
            sqlite_where=text("is_primary = 1 AND association_status <> 'archived'"),
        ),
    )


class OrganizationMarket(Base):
    """Geographic and currency market configuration owned by an organization."""

    __tablename__ = "organization_markets"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    country_code: Mapped[str] = mapped_column(String(2), nullable=False)
    region_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    language_code: Mapped[str] = mapped_column(
        String(16), nullable=False, default="en-US", server_default="en-US"
    )
    currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, default="USD", server_default="USD"
    )
    timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, default="America/New_York", server_default="America/New_York"
    )
    is_primary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="active", server_default="active"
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
            "country_code",
            "language_code",
            "currency_code",
            name="uq_org_markets_tuple",
        ),
        Index("ix_organization_markets_organization_id", "organization_id"),
        Index(
            "uq_org_markets_single_primary",
            "organization_id",
            unique=True,
            postgresql_where=text("is_primary = true AND status = 'active'"),
            sqlite_where=text("is_primary = 1 AND status = 'active'"),
        ),
    )
