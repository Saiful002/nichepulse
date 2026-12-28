"""Tenant-scoped Business Profile, Own Brands, and Organization Markets service."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.models.brand import Brand
from app.models.business_profile import BusinessProfile, OrganizationBrand, OrganizationMarket
from app.models.competitor import Competitor
from app.models.data_source import ReviewRequest, SourceSubscription
from app.models.industry import Industry
from app.schemas.business_config import (
    BusinessProfileCompletenessResponse,
    BusinessProfileResponse,
    BusinessProfileUpsertRequest,
    OrganizationBrandCreateRequest,
    OrganizationBrandResponse,
    OrganizationBrandUpdateRequest,
    OrganizationMarketCreateRequest,
    OrganizationMarketResponse,
    OrganizationMarketUpdateRequest,
)
from app.services.audit_service import record_audit_event
from app.utils.market_validation import (
    validate_country_code,
    validate_currency_code,
    validate_language_code,
    validate_timezone_name,
)
from app.utils.url_normalization import normalize_website_url


def get_business_profile(db: Session, *, tenant: TenantContext) -> BusinessProfileResponse | None:
    profile = db.execute(
        select(BusinessProfile).where(BusinessProfile.organization_id == tenant.organization_id)
    ).scalar_one_or_none()
    return BusinessProfileResponse.model_validate(profile) if profile else None


def upsert_business_profile(
    db: Session, *, tenant: TenantContext, payload: BusinessProfileUpsertRequest
) -> BusinessProfileResponse:
    country = validate_country_code(payload.primary_market_country_code)
    canonical_url = None
    if payload.website_url:
        canonical_url, _, _ = normalize_website_url(payload.website_url)

    if payload.primary_industry_id is not None:
        ind = db.execute(
            select(Industry).where(
                Industry.id == payload.primary_industry_id,
                Industry.status == "active",
            )
        ).scalar_one_or_none()
        if ind is None:
            raise BadRequestException("Selected primary industry does not exist or is archived.")

    now = datetime.now(UTC)
    profile = db.execute(
        select(BusinessProfile).where(BusinessProfile.organization_id == tenant.organization_id)
    ).scalar_one_or_none()

    if profile is None:
        profile = BusinessProfile(
            organization_id=tenant.organization_id,
            business_name=payload.business_name.strip(),
            business_description=payload.business_description.strip(),
            website_url=canonical_url,
            primary_industry_id=payload.primary_industry_id,
            business_model=payload.business_model,
            company_size_range=payload.company_size_range,
            revenue_range=payload.revenue_range,
            primary_market_country_code=country,
            target_customer_description=payload.target_customer_description.strip(),
            primary_business_goal=payload.primary_business_goal.strip(),
            business_objectives_json=[o.strip() for o in payload.business_objectives if o.strip()],
            onboarding_status="in_progress",
            created_at=now,
            updated_at=now,
        )
        db.add(profile)
    else:
        profile.business_name = payload.business_name.strip()
        profile.business_description = payload.business_description.strip()
        profile.website_url = canonical_url
        profile.primary_industry_id = payload.primary_industry_id
        profile.business_model = payload.business_model
        profile.company_size_range = payload.company_size_range
        profile.revenue_range = payload.revenue_range
        profile.primary_market_country_code = country
        profile.target_customer_description = payload.target_customer_description.strip()
        profile.primary_business_goal = payload.primary_business_goal.strip()
        profile.business_objectives_json = [
            o.strip() for o in payload.business_objectives if o.strip()
        ]
        profile.updated_at = now

    db.flush()
    record_audit_event(
        db,
        action="business_profile.updated",
        resource_type="business_profile",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=profile.id,
    )
    db.commit()
    return BusinessProfileResponse.model_validate(profile)


def compute_business_profile_completeness(
    db: Session, *, tenant: TenantContext
) -> BusinessProfileCompletenessResponse:
    profile = db.execute(
        select(BusinessProfile).where(BusinessProfile.organization_id == tenant.organization_id)
    ).scalar_one_or_none()
    if profile is None:
        return BusinessProfileCompletenessResponse(
            completion_percentage=0,
            is_complete=False,
            missing_fields=[
                "business_name",
                "primary_industry_id",
                "business_model",
                "primary_market_country_code",
                "business_objectives",
            ],
        )

    checks = {
        "business_name": bool(profile.business_name and len(profile.business_name.strip()) >= 2),
        "primary_industry_id": profile.primary_industry_id is not None,
        "business_model": bool(profile.business_model),
        "primary_market_country_code": bool(profile.primary_market_country_code),
        "business_objectives": len(profile.business_objectives_json or []) > 0,
    }
    missing = [field for field, ok in checks.items() if not ok]
    pct = int(round((sum(1 for ok in checks.values() if ok) / len(checks)) * 100))
    return BusinessProfileCompletenessResponse(
        completion_percentage=pct,
        is_complete=(len(missing) == 0),
        missing_fields=missing,
    )


# --- Own Brands ---


def list_organization_brands(
    db: Session, *, tenant: TenantContext, include_archived: bool = False
) -> list[OrganizationBrandResponse]:
    stmt = select(OrganizationBrand).where(
        OrganizationBrand.organization_id == tenant.organization_id
    )
    if not include_archived:
        stmt = stmt.where(OrganizationBrand.association_status != "archived")
    rows = (
        db.execute(
            stmt.order_by(OrganizationBrand.is_primary.desc(), OrganizationBrand.created_at.asc())
        )
        .scalars()
        .all()
    )
    return [OrganizationBrandResponse.model_validate(r) for r in rows]


def create_organization_brand(
    db: Session,
    *,
    tenant: TenantContext,
    payload: OrganizationBrandCreateRequest,
    settings: Settings,
) -> OrganizationBrandResponse:
    active_count = int(
        db.execute(
            select(func.count(OrganizationBrand.id)).where(
                OrganizationBrand.organization_id == tenant.organization_id,
                OrganizationBrand.association_status != "archived",
            )
        ).scalar_one()
        or 0
    )
    if active_count >= settings.max_own_brands_per_workspace:
        raise BadRequestException(
            f"Maximum own brands limit ({settings.max_own_brands_per_workspace}) reached."
        )

    canonical_url = None
    if payload.website_url:
        canonical_url, _, _ = normalize_website_url(payload.website_url)

    assoc_status = "private"
    if payload.brand_id is not None:
        global_brand = db.execute(
            select(Brand).where(Brand.id == payload.brand_id, Brand.status == "approved")
        ).scalar_one_or_none()
        if global_brand is None:
            raise BadRequestException("Referenced global brand is not approved or does not exist.")
        assoc_status = "linked_unverified"

    is_primary = payload.is_primary or (active_count == 0)
    now = datetime.now(UTC)

    if is_primary:
        db.execute(
            update(OrganizationBrand)
            .where(
                OrganizationBrand.organization_id == tenant.organization_id,
                OrganizationBrand.is_primary.is_(True),
            )
            .values(is_primary=False, updated_at=now)
        )
        db.flush()

    row = OrganizationBrand(
        organization_id=tenant.organization_id,
        brand_id=payload.brand_id,
        brand_name=payload.brand_name.strip(),
        website_url=canonical_url,
        association_status="pending_review" if payload.request_global_review else assoc_status,
        is_primary=is_primary,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.flush()

    if payload.request_global_review and payload.brand_id is None:
        db.add(
            ReviewRequest(
                organization_id=tenant.organization_id,
                requested_by_user_id=tenant.user.id,
                request_type="new_brand",
                target_resource_id=row.id,
                submitted_payload_json={
                    "brand_name": row.brand_name,
                    "website_url": row.website_url,
                },
                status="pending",
                created_at=now,
                updated_at=now,
            )
        )

    record_audit_event(
        db,
        action="organization_brand.created",
        resource_type="organization_brand",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=row.id,
    )
    db.commit()
    return OrganizationBrandResponse.model_validate(row)


def update_organization_brand(
    db: Session,
    *,
    tenant: TenantContext,
    org_brand_id: uuid.UUID,
    payload: OrganizationBrandUpdateRequest,
) -> OrganizationBrandResponse:
    row = db.execute(
        select(OrganizationBrand).where(
            OrganizationBrand.id == org_brand_id,
            OrganizationBrand.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundException("Own brand not found.")

    if payload.brand_name is not None:
        row.brand_name = payload.brand_name.strip()
    if payload.website_url is not None:
        canonical, _, _ = normalize_website_url(payload.website_url)
        row.website_url = canonical
    if payload.brand_id is not None:
        global_brand = db.execute(
            select(Brand).where(Brand.id == payload.brand_id, Brand.status == "approved")
        ).scalar_one_or_none()
        if global_brand is None:
            raise BadRequestException("Referenced global brand is not approved.")
        row.brand_id = payload.brand_id
        row.association_status = "linked_unverified"

    row.updated_at = datetime.now(UTC)
    db.commit()
    return OrganizationBrandResponse.model_validate(row)


def set_primary_organization_brand(
    db: Session, *, tenant: TenantContext, org_brand_id: uuid.UUID
) -> OrganizationBrandResponse:
    row = db.execute(
        select(OrganizationBrand).where(
            OrganizationBrand.id == org_brand_id,
            OrganizationBrand.organization_id == tenant.organization_id,
            OrganizationBrand.association_status != "archived",
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundException("Active own brand not found.")

    now = datetime.now(UTC)
    db.execute(
        update(OrganizationBrand)
        .where(
            OrganizationBrand.organization_id == tenant.organization_id,
            OrganizationBrand.is_primary.is_(True),
        )
        .values(is_primary=False, updated_at=now)
    )
    db.flush()
    row.is_primary = True
    row.updated_at = now
    db.commit()
    return OrganizationBrandResponse.model_validate(row)


def archive_organization_brand(
    db: Session, *, tenant: TenantContext, org_brand_id: uuid.UUID
) -> OrganizationBrandResponse:
    row = db.execute(
        select(OrganizationBrand).where(
            OrganizationBrand.id == org_brand_id,
            OrganizationBrand.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundException("Own brand not found.")

    row.association_status = "archived"
    row.is_primary = False
    row.updated_at = datetime.now(UTC)
    db.commit()
    return OrganizationBrandResponse.model_validate(row)


# --- Organization Markets ---


def list_markets(
    db: Session, *, tenant: TenantContext, include_archived: bool = False
) -> list[OrganizationMarketResponse]:
    stmt = select(OrganizationMarket).where(
        OrganizationMarket.organization_id == tenant.organization_id
    )
    if not include_archived:
        stmt = stmt.where(OrganizationMarket.status == "active")
    rows = (
        db.execute(
            stmt.order_by(OrganizationMarket.is_primary.desc(), OrganizationMarket.created_at.asc())
        )
        .scalars()
        .all()
    )
    return [OrganizationMarketResponse.model_validate(r) for r in rows]


def create_market(
    db: Session,
    *,
    tenant: TenantContext,
    payload: OrganizationMarketCreateRequest,
    settings: Settings,
) -> OrganizationMarketResponse:
    country = validate_country_code(payload.country_code)
    currency = validate_currency_code(payload.currency_code)
    language = validate_language_code(payload.language_code)
    tz = validate_timezone_name(payload.timezone)

    active_count = int(
        db.execute(
            select(func.count(OrganizationMarket.id)).where(
                OrganizationMarket.organization_id == tenant.organization_id,
                OrganizationMarket.status == "active",
            )
        ).scalar_one()
        or 0
    )
    if active_count >= settings.max_active_markets_per_workspace:
        raise BadRequestException(
            f"Maximum active markets limit ({settings.max_active_markets_per_workspace}) reached."
        )

    dup = db.execute(
        select(OrganizationMarket).where(
            OrganizationMarket.organization_id == tenant.organization_id,
            OrganizationMarket.country_code == country,
            OrganizationMarket.language_code == language,
            OrganizationMarket.currency_code == currency,
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictException("This market configuration already exists for your workspace.")

    is_primary = payload.is_primary or (active_count == 0)
    now = datetime.now(UTC)

    if is_primary:
        db.execute(
            update(OrganizationMarket)
            .where(
                OrganizationMarket.organization_id == tenant.organization_id,
                OrganizationMarket.is_primary.is_(True),
            )
            .values(is_primary=False, updated_at=now)
        )
        db.flush()

    market = OrganizationMarket(
        organization_id=tenant.organization_id,
        country_code=country,
        region_code=payload.region_code.strip() if payload.region_code else None,
        language_code=language,
        currency_code=currency,
        timezone=tz,
        is_primary=is_primary,
        status="active",
        created_at=now,
        updated_at=now,
    )
    db.add(market)
    db.flush()
    record_audit_event(
        db,
        action="market.created",
        resource_type="organization_market",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=market.id,
        metadata={"country_code": country, "currency_code": currency},
    )
    db.commit()
    return OrganizationMarketResponse.model_validate(market)


def update_market(
    db: Session,
    *,
    tenant: TenantContext,
    market_id: uuid.UUID,
    payload: OrganizationMarketUpdateRequest,
) -> OrganizationMarketResponse:
    market = db.execute(
        select(OrganizationMarket).where(
            OrganizationMarket.id == market_id,
            OrganizationMarket.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if market is None:
        raise NotFoundException("Market not found.")

    if payload.region_code is not None:
        market.region_code = payload.region_code.strip() or None
    if payload.language_code is not None:
        market.language_code = validate_language_code(payload.language_code)
    if payload.currency_code is not None:
        market.currency_code = validate_currency_code(payload.currency_code)
    if payload.timezone is not None:
        market.timezone = validate_timezone_name(payload.timezone)

    market.updated_at = datetime.now(UTC)
    db.commit()
    return OrganizationMarketResponse.model_validate(market)


def set_primary_market(
    db: Session, *, tenant: TenantContext, market_id: uuid.UUID
) -> OrganizationMarketResponse:
    market = db.execute(
        select(OrganizationMarket).where(
            OrganizationMarket.id == market_id,
            OrganizationMarket.organization_id == tenant.organization_id,
            OrganizationMarket.status == "active",
        )
    ).scalar_one_or_none()
    if market is None:
        raise NotFoundException("Active market not found.")

    now = datetime.now(UTC)
    db.execute(
        update(OrganizationMarket)
        .where(
            OrganizationMarket.organization_id == tenant.organization_id,
            OrganizationMarket.is_primary.is_(True),
        )
        .values(is_primary=False, updated_at=now)
    )
    db.flush()
    market.is_primary = True
    market.updated_at = now
    db.commit()
    return OrganizationMarketResponse.model_validate(market)


def archive_market(
    db: Session, *, tenant: TenantContext, market_id: uuid.UUID
) -> OrganizationMarketResponse:
    market = db.execute(
        select(OrganizationMarket).where(
            OrganizationMarket.id == market_id,
            OrganizationMarket.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if market is None:
        raise NotFoundException("Market not found.")
    if market.is_primary:
        raise ConflictException("Set another market as primary before archiving this market.")

    active_deps = int(
        db.execute(
            select(func.count(Competitor.id)).where(
                Competitor.organization_id == tenant.organization_id,
                Competitor.organization_market_id == market_id,
                Competitor.tracking_status != "archived",
            )
        ).scalar_one()
        or 0
    )
    active_subs = int(
        db.execute(
            select(func.count(SourceSubscription.id)).where(
                SourceSubscription.organization_id == tenant.organization_id,
                SourceSubscription.organization_market_id == market_id,
            )
        ).scalar_one()
        or 0
    )
    if active_deps > 0 or active_subs > 0:
        raise ConflictException(
            "Cannot archive a market with active competitors or source subscriptions."
        )

    market.status = "archived"
    market.updated_at = datetime.now(UTC)
    db.commit()
    return OrganizationMarketResponse.model_validate(market)
