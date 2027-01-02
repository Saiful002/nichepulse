"""Tenant-scoped Competitor management, limits, filtering, and lifecycle service."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.models.brand import Brand
from app.models.business_profile import OrganizationBrand, OrganizationMarket
from app.models.competitor import Competitor
from app.models.data_source import SourceSubscription
from app.models.organization import Organization
from app.schemas.business_config import (
    CompetitorCreateRequest,
    CompetitorResponse,
    CompetitorUpdateRequest,
)
from app.services.audit_service import record_audit_event
from app.services.brand_service import normalize_brand_name
from app.services.entitlement_service import resolve_entitlements
from app.utils.url_normalization import normalize_website_url


@dataclass(frozen=True)
class WorkspaceCompetitorCapacity:
    max_total_competitors: int
    max_auto_competitors: int
    active_total_competitors: int
    active_manual_competitors: int
    active_auto_competitors: int
    available_total_slots: int
    available_auto_slots: int


def get_workspace_competitor_capacity(
    db: Session,
    *,
    organization_id: uuid.UUID,
    settings: Settings,
    lock_workspace: bool = False,
) -> WorkspaceCompetitorCapacity:
    """Compute active total/manual/AI competitor counts with optional transactional workspace lock."""
    if lock_workspace and db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            select(Organization.id).where(Organization.id == organization_id).with_for_update()
        ).scalar_one_or_none()

    active_total = int(
        db.execute(
            select(func.count(Competitor.id)).where(
                Competitor.organization_id == organization_id,
                Competitor.tracking_status != "archived",
            )
        ).scalar_one()
        or 0
    )
    active_auto = int(
        db.execute(
            select(func.count(Competitor.id)).where(
                Competitor.organization_id == organization_id,
                Competitor.tracking_status != "archived",
                Competitor.addition_method == "ai_discovery",
            )
        ).scalar_one()
        or 0
    )
    active_manual = max(0, active_total - active_auto)
    ent = resolve_entitlements(db, organization_id=organization_id, settings=settings)
    max_total = min(
        settings.max_active_competitors_per_workspace,
        ent.get_limit("competitors_per_workspace", settings.max_active_competitors_per_workspace),
    )
    max_auto = min(
        settings.max_ai_discovered_competitors_per_workspace,
        ent.get_limit(
            "auto_competitors_per_workspace", settings.max_ai_discovered_competitors_per_workspace
        ),
    )
    available_total = max(0, max_total - active_total)
    available_auto = max(0, min(max_auto - active_auto, max_total - active_total))

    return WorkspaceCompetitorCapacity(
        max_total_competitors=max_total,
        max_auto_competitors=max_auto,
        active_total_competitors=active_total,
        active_manual_competitors=active_manual,
        active_auto_competitors=active_auto,
        available_total_slots=available_total,
        available_auto_slots=available_auto,
    )


def _hydrate_competitor(db: Session, comp: Competitor) -> CompetitorResponse:
    brand = (
        db.execute(select(Brand).where(Brand.id == comp.brand_id)).scalar_one_or_none()
        if comp.brand_id
        else None
    )
    market = db.execute(
        select(OrganizationMarket).where(OrganizationMarket.id == comp.organization_market_id)
    ).scalar_one_or_none()
    source_count = int(
        db.execute(
            select(func.count(SourceSubscription.id)).where(
                SourceSubscription.organization_id == comp.organization_id,
                SourceSubscription.competitor_id == comp.id,
            )
        ).scalar_one()
        or 0
    )

    website_url = comp.custom_website_url or (brand.official_website_url if brand else None)
    primary_domain = brand.primary_domain if brand else None
    if not primary_domain and website_url:
        try:
            _, _, primary_domain = normalize_website_url(website_url)
        except BadRequestException:
            primary_domain = None

    return CompetitorResponse(
        id=comp.id,
        organization_id=comp.organization_id,
        brand_id=comp.brand_id,
        brand_name=brand.name if brand else (comp.custom_brand_name or "Unnamed Competitor"),
        website_url=website_url,
        primary_domain=primary_domain,
        organization_market_id=comp.organization_market_id,
        market_country_code=market.country_code if market else None,
        competitor_type=comp.competitor_type,
        priority=comp.priority,
        tracking_status=comp.tracking_status,
        private_notes=comp.private_notes,
        addition_method=comp.addition_method,
        discovery_job_id=comp.discovery_job_id,
        discovery_candidate_id=comp.discovery_candidate_id,
        relevance_score=comp.relevance_score,
        relevance_classification=comp.relevance_classification,
        discovery_reason=comp.discovery_reason,
        discovered_at=comp.discovered_at,
        configured_source_count=source_count,
        created_at=comp.created_at,
        updated_at=comp.updated_at,
        archived_at=comp.archived_at,
    )


def _check_own_brand_conflict(
    db: Session,
    *,
    organization_id: uuid.UUID,
    brand_id: uuid.UUID | None,
    brand_name: str | None,
) -> None:
    own_brands = (
        db.execute(
            select(OrganizationBrand).where(
                OrganizationBrand.organization_id == organization_id,
                OrganizationBrand.association_status != "archived",
            )
        )
        .scalars()
        .all()
    )
    norm_candidate = normalize_brand_name(brand_name) if brand_name else None
    for ob in own_brands:
        if brand_id is not None and ob.brand_id == brand_id:
            raise ConflictException("You cannot track your own brand as a competitor.")
        if norm_candidate and normalize_brand_name(ob.brand_name) == norm_candidate:
            raise ConflictException("You cannot track your own brand as a competitor.")


def create_competitor(
    db: Session,
    *,
    tenant: TenantContext,
    payload: CompetitorCreateRequest,
    settings: Settings,
) -> CompetitorResponse:
    if payload.brand_id is None and not payload.custom_brand_name:
        raise BadRequestException("Provide either an approved brand_id or a custom_brand_name.")

    market = db.execute(
        select(OrganizationMarket).where(
            OrganizationMarket.id == payload.organization_market_id,
            OrganizationMarket.organization_id == tenant.organization_id,
            OrganizationMarket.status == "active",
        )
    ).scalar_one_or_none()
    if market is None:
        raise BadRequestException(
            "Selected market does not belong to this workspace or is archived."
        )

    capacity = get_workspace_competitor_capacity(
        db, organization_id=tenant.organization_id, settings=settings, lock_workspace=True
    )
    if capacity.available_total_slots <= 0:
        raise BadRequestException(
            f"Active competitor limit ({settings.max_active_competitors_per_workspace}) reached."
        )

    brand: Brand | None = None
    canonical_url = None
    if payload.brand_id is not None:
        brand = db.execute(
            select(Brand).where(Brand.id == payload.brand_id, Brand.status == "approved")
        ).scalar_one_or_none()
        if brand is None:
            raise BadRequestException("Selected brand is not approved in the global directory.")

        dup = db.execute(
            select(Competitor).where(
                Competitor.organization_id == tenant.organization_id,
                Competitor.brand_id == brand.id,
                Competitor.organization_market_id == market.id,
                Competitor.tracking_status != "archived",
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise ConflictException("This brand is already tracked in the selected market.")
        _check_own_brand_conflict(
            db, organization_id=tenant.organization_id, brand_id=brand.id, brand_name=brand.name
        )
        tracking_status = "configured"
    else:
        if payload.custom_website_url:
            canonical_url, _, _ = normalize_website_url(payload.custom_website_url)
        _check_own_brand_conflict(
            db,
            organization_id=tenant.organization_id,
            brand_id=None,
            brand_name=payload.custom_brand_name,
        )
        # Prevent duplicate active custom name in same market
        norm_custom = normalize_brand_name(payload.custom_brand_name or "")
        existing_customs = (
            db.execute(
                select(Competitor).where(
                    Competitor.organization_id == tenant.organization_id,
                    Competitor.brand_id.is_(None),
                    Competitor.organization_market_id == market.id,
                    Competitor.tracking_status != "archived",
                )
            )
            .scalars()
            .all()
        )
        if any(
            normalize_brand_name(c.custom_brand_name or "") == norm_custom for c in existing_customs
        ):
            raise ConflictException(
                "A custom competitor with this name already exists in this market."
            )
        tracking_status = "pending_review"

    now = datetime.now(UTC)
    comp = Competitor(
        organization_id=tenant.organization_id,
        brand_id=brand.id if brand else None,
        organization_market_id=market.id,
        custom_brand_name=payload.custom_brand_name.strip() if payload.custom_brand_name else None,
        custom_website_url=canonical_url,
        competitor_type=payload.competitor_type,
        priority=payload.priority,
        tracking_status=tracking_status,
        private_notes=payload.private_notes.strip(),
        added_by_user_id=tenant.user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(comp)
    db.flush()

    record_audit_event(
        db,
        action="competitor.added",
        resource_type="competitor",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=comp.id,
        metadata={"tracking_status": tracking_status, "priority": comp.priority},
    )
    db.commit()
    return _hydrate_competitor(db, comp)


def list_competitors(
    db: Session,
    *,
    tenant: TenantContext,
    search: str | None = None,
    competitor_type: str | None = None,
    priority: str | None = None,
    market_id: uuid.UUID | None = None,
    tracking_status: str | None = None,
    addition_method: str | None = None,
    min_relevance_score: int | None = None,
    include_archived: bool = False,
    sort_by: str = "created_at",
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[CompetitorResponse], int]:
    stmt = select(Competitor).where(Competitor.organization_id == tenant.organization_id)
    if tracking_status:
        stmt = stmt.where(Competitor.tracking_status == tracking_status)
    elif not include_archived:
        stmt = stmt.where(Competitor.tracking_status != "archived")

    if competitor_type:
        stmt = stmt.where(Competitor.competitor_type == competitor_type)
    if priority:
        stmt = stmt.where(Competitor.priority == priority)
    if market_id:
        stmt = stmt.where(Competitor.organization_market_id == market_id)
    if addition_method:
        stmt = stmt.where(Competitor.addition_method == addition_method)
    if min_relevance_score is not None:
        stmt = stmt.where(Competitor.relevance_score >= min_relevance_score)
    if search:
        pat = f"%{search.strip().lower()}%"
        matching_brand_ids = select(Brand.id).where(Brand.normalized_name.like(pat))
        stmt = stmt.where(
            or_(
                func.lower(func.coalesce(Competitor.custom_brand_name, "")).like(pat),
                Competitor.brand_id.in_(matching_brand_ids),
            )
        )

    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one() or 0)
    order_col = (
        func.lower(func.coalesce(Competitor.custom_brand_name, "")).asc()
        if sort_by == "name"
        else Competitor.created_at.desc()
    )
    rows = (
        db.execute(stmt.order_by(order_col).offset((page - 1) * page_size).limit(page_size))
        .scalars()
        .all()
    )
    return [_hydrate_competitor(db, r) for r in rows], total


def get_competitor(
    db: Session, *, tenant: TenantContext, competitor_id: uuid.UUID
) -> CompetitorResponse:
    comp = db.execute(
        select(Competitor).where(
            Competitor.id == competitor_id,
            Competitor.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if comp is None:
        raise NotFoundException("Competitor not found.")
    return _hydrate_competitor(db, comp)


def update_competitor(
    db: Session,
    *,
    tenant: TenantContext,
    competitor_id: uuid.UUID,
    payload: CompetitorUpdateRequest,
) -> CompetitorResponse:
    comp = db.execute(
        select(Competitor).where(
            Competitor.id == competitor_id,
            Competitor.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if comp is None:
        raise NotFoundException("Competitor not found.")

    if payload.organization_market_id is not None:
        market = db.execute(
            select(OrganizationMarket).where(
                OrganizationMarket.id == payload.organization_market_id,
                OrganizationMarket.organization_id == tenant.organization_id,
                OrganizationMarket.status == "active",
            )
        ).scalar_one_or_none()
        if market is None:
            raise BadRequestException("Selected market is invalid for this workspace.")
        comp.organization_market_id = market.id

    if payload.custom_brand_name is not None and comp.brand_id is None:
        comp.custom_brand_name = payload.custom_brand_name.strip()
    if payload.custom_website_url is not None and comp.brand_id is None:
        canonical, _, _ = normalize_website_url(payload.custom_website_url)
        comp.custom_website_url = canonical
    if payload.competitor_type is not None:
        comp.competitor_type = payload.competitor_type
    if payload.priority is not None:
        comp.priority = payload.priority
    if payload.private_notes is not None:
        comp.private_notes = payload.private_notes.strip()

    comp.updated_at = datetime.now(UTC)
    record_audit_event(
        db,
        action="competitor.updated",
        resource_type="competitor",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=comp.id,
    )
    db.commit()
    return _hydrate_competitor(db, comp)


def transition_competitor_status(
    db: Session,
    *,
    tenant: TenantContext,
    competitor_id: uuid.UUID,
    action: str,
    settings: Settings,
) -> CompetitorResponse:
    comp = db.execute(
        select(Competitor).where(
            Competitor.id == competitor_id,
            Competitor.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if comp is None:
        raise NotFoundException("Competitor not found.")

    now = datetime.now(UTC)
    if action == "pause":
        if comp.tracking_status not in ("configured", "pending_review"):
            raise BadRequestException(
                "Only configured or pending-review competitors can be paused."
            )
        comp.tracking_status = "paused"
    elif action == "resume":
        if comp.tracking_status != "paused":
            raise BadRequestException("Only paused competitors can be resumed.")
        comp.tracking_status = "configured" if comp.brand_id is not None else "pending_review"
    elif action == "archive":
        if comp.tracking_status == "archived":
            raise BadRequestException("Competitor is already archived.")
        comp.tracking_status = "archived"
        comp.archived_at = now
    elif action == "restore":
        if comp.tracking_status != "archived":
            raise BadRequestException("Only archived competitors can be restored.")
        capacity = get_workspace_competitor_capacity(
            db, organization_id=tenant.organization_id, settings=settings, lock_workspace=True
        )
        if capacity.available_total_slots <= 0:
            raise BadRequestException(
                f"Active competitor limit ({settings.max_active_competitors_per_workspace}) reached."
            )
        if comp.addition_method == "ai_discovery" and capacity.available_auto_slots <= 0:
            raise BadRequestException(
                "Active AI-discovered competitor limit "
                f"({settings.max_ai_discovered_competitors_per_workspace}) reached."
            )
        comp.tracking_status = "configured" if comp.brand_id is not None else "pending_review"
        comp.archived_at = None
    else:
        raise BadRequestException("Unsupported competitor lifecycle transition.")

    comp.updated_at = now
    record_audit_event(
        db,
        action=f"competitor.{action}d" if not action.endswith("e") else f"competitor.{action}d",
        resource_type="competitor",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=comp.id,
        metadata={"tracking_status": comp.tracking_status},
    )
    db.commit()
    return _hydrate_competitor(db, comp)
