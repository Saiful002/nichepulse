"""Intelligence categories, workspace monitoring preferences, and competitor overrides."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class IntelligenceCategory(Base):
    """Global reference intelligence category (collected source signal vs derived AI output)."""

    __tablename__ = "intelligence_categories"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    category_kind: Mapped[str] = mapped_column(
        String(32), nullable=False, default="collected", server_default="collected"
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="active", server_default="active"
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class MonitoringPreference(Base):
    """Workspace-level monitoring preference per intelligence category."""

    __tablename__ = "monitoring_preferences"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    intelligence_category_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("intelligence_categories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    is_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    desired_frequency: Mapped[str] = mapped_column(
        String(24), nullable=False, default="weekly", server_default="weekly"
    )
    importance: Mapped[str] = mapped_column(
        String(16), nullable=False, default="medium", server_default="medium"
    )
    notification_preference: Mapped[str] = mapped_column(
        String(32), nullable=False, default="weekly_digest", server_default="weekly_digest"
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
            "intelligence_category_id",
            name="uq_monitoring_prefs_org_category",
        ),
        Index("ix_monitoring_preferences_organization_id", "organization_id"),
    )


class CompetitorMonitoringOverride(Base):
    """Optional per-competitor override of workspace monitoring preferences."""

    __tablename__ = "competitor_monitoring_overrides"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    competitor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("competitors.id", ondelete="CASCADE"),
        nullable=False,
    )
    intelligence_category_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("intelligence_categories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    is_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    desired_frequency: Mapped[str] = mapped_column(
        String(24), nullable=False, default="weekly", server_default="weekly"
    )
    importance: Mapped[str] = mapped_column(
        String(16), nullable=False, default="medium", server_default="medium"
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
            "competitor_id",
            "intelligence_category_id",
            name="uq_competitor_override_org_comp_cat",
        ),
        Index("ix_comp_monitoring_overrides_org_id", "organization_id"),
        Index("ix_comp_monitoring_overrides_comp_id", "competitor_id"),
    )
