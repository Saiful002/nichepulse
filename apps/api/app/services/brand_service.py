"""Global canonical brand directory, duplicate detection, and controlled brand merge service."""

import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.core.security import generate_workspace_slug
from app.models.brand import Brand, BrandAlias, BrandDomain, BrandIndustry
from app.models.business_profile import OrganizationBrand
from app.models.competitor import Competitor
from app.models.data_source import DataSource
from app.schemas.industry_brand import (
    BrandCreateRequest,
    BrandMergePreviewResponse,
    BrandResponse,
    BrandUpdateRequest,
)
from app.services.audit_service import record_audit_event
from app.utils.market_validation import validate_country_code
from app.utils.url_normalization import (
    is_shared_marketplace_domain,
    normalize_domain,
    normalize_website_url,
)


def normalize_brand_name(name: str) -> str:
    return " ".join(name.strip().lower().split())


def _hydrate_brand(db: Session, brand: Brand) -> BrandResponse:
    aliases = list(
        db.execute(select(BrandAlias.alias).where(BrandAlias.brand_id == brand.id)).scalars().all()
    )
    domains = list(
        db.execute(select(BrandDomain.domain).where(BrandDomain.brand_id == brand.id))
        .scalars()
        .all()
    )
    industry_ids = list(
        db.execute(select(BrandIndustry.industry_id).where(BrandIndustry.brand_id == brand.id))
        .scalars()
        .all()
    )
    return BrandResponse(
        id=brand.id,
        name=brand.name,
        slug=brand.slug,
        description=brand.description,
        official_website_url=brand.official_website_url,
        primary_domain=brand.primary_domain,
        headquarters_country_code=brand.headquarters_country_code,
        logo_url=brand.logo_url,
        status=brand.status,
        verification_status=brand.verification_status,
        merged_into_brand_id=brand.merged_into_brand_id,
        created_at=brand.created_at,
        updated_at=brand.updated_at,
        aliases=aliases,
        domains=domains,
        industry_ids=industry_ids,
    )


def list_brands(
    db: Session,
    *,
    search: str | None = None,
    domain: str | None = None,
    industry_id: uuid.UUID | None = None,
    country_code: str | None = None,
    status_filter: str | None = "approved",
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[BrandResponse], int]:
    stmt = select(Brand)
    if status_filter:
        stmt = stmt.where(Brand.status == status_filter)
    if country_code:
        stmt = stmt.where(Brand.headquarters_country_code == country_code.strip().upper())
    if industry_id:
        stmt = stmt.where(
            Brand.id.in_(
                select(BrandIndustry.brand_id).where(BrandIndustry.industry_id == industry_id)
            )
        )
    if domain:
        norm_dom = normalize_domain(domain)
        stmt = stmt.where(
            or_(
                Brand.primary_domain == norm_dom,
                Brand.id.in_(select(BrandDomain.brand_id).where(BrandDomain.domain == norm_dom)),
            )
        )
    if search:
        pat = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            or_(
                Brand.normalized_name.like(pat),
                func.coalesce(Brand.primary_domain, "").like(pat),
                Brand.id.in_(
                    select(BrandAlias.brand_id).where(BrandAlias.normalized_alias.like(pat))
                ),
            )
        )

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    offset = (page - 1) * page_size
    rows = (
        db.execute(stmt.order_by(Brand.name.asc()).offset(offset).limit(page_size)).scalars().all()
    )
    return [_hydrate_brand(db, b) for b in rows], int(total or 0)


def get_brand(db: Session, *, brand_id: uuid.UUID, approved_only: bool = True) -> BrandResponse:
    stmt = select(Brand).where(Brand.id == brand_id)
    if approved_only:
        stmt = stmt.where(Brand.status == "approved")
    brand = db.execute(stmt).scalar_one_or_none()
    if brand is None:
        raise NotFoundException("Brand not found.")
    return _hydrate_brand(db, brand)


def find_duplicate_candidates(
    db: Session, *, name: str, website_url: str | None = None
) -> list[BrandResponse]:
    """Identify candidate duplicate brands by normalized name, alias, or non-marketplace domain."""
    norm_name = normalize_brand_name(name)
    candidate_ids: set[uuid.UUID] = set()

    # Exact or alias name match
    name_matches = (
        db.execute(
            select(Brand.id).where(
                Brand.status.in_(["approved", "pending"]),
                or_(
                    Brand.normalized_name == norm_name,
                    Brand.id.in_(
                        select(BrandAlias.brand_id).where(BrandAlias.normalized_alias == norm_name)
                    ),
                ),
            )
        )
        .scalars()
        .all()
    )
    candidate_ids.update(name_matches)

    if website_url:
        _, _, domain = normalize_website_url(website_url)
        if not is_shared_marketplace_domain(domain):
            domain_matches = (
                db.execute(
                    select(Brand.id).where(
                        Brand.status.in_(["approved", "pending"]),
                        or_(
                            Brand.primary_domain == domain,
                            Brand.id.in_(
                                select(BrandDomain.brand_id).where(BrandDomain.domain == domain)
                            ),
                        ),
                    )
                )
                .scalars()
                .all()
            )
            candidate_ids.update(domain_matches)

    if not candidate_ids:
        return []

    brands = db.execute(select(Brand).where(Brand.id.in_(candidate_ids))).scalars().all()
    return [_hydrate_brand(db, b) for b in brands]


def create_brand(
    db: Session, *, actor_user_id: uuid.UUID, payload: BrandCreateRequest
) -> BrandResponse:
    canonical_url = None
    primary_domain = None
    if payload.official_website_url:
        canonical_url, _, primary_domain = normalize_website_url(payload.official_website_url)

    country = (
        validate_country_code(payload.headquarters_country_code)
        if payload.headquarters_country_code
        else None
    )

    slug = generate_workspace_slug(payload.name)
    if db.execute(select(Brand).where(Brand.slug == slug)).scalar_one_or_none():
        slug = f"{slug}-{secrets.token_hex(2)}"

    now = datetime.now(UTC)
    brand = Brand(
        name=payload.name.strip(),
        normalized_name=normalize_brand_name(payload.name),
        slug=slug,
        description=payload.description.strip(),
        official_website_url=canonical_url,
        primary_domain=primary_domain,
        headquarters_country_code=country,
        logo_url=payload.logo_url,
        status=payload.status,
        verification_status=payload.verification_status,
        created_at=now,
        updated_at=now,
    )
    db.add(brand)
    db.flush()

    for idx, ind_id in enumerate(payload.industry_ids):
        db.add(
            BrandIndustry(
                brand_id=brand.id,
                industry_id=ind_id,
                is_primary=(idx == 0),
                created_at=now,
            )
        )

    for alias in payload.aliases:
        db.add(
            BrandAlias(
                brand_id=brand.id,
                alias=alias.alias.strip(),
                normalized_alias=normalize_brand_name(alias.alias),
                alias_type=alias.alias_type,
                created_at=now,
            )
        )

    seen_domains: set[str] = set()
    if primary_domain and not is_shared_marketplace_domain(primary_domain):
        seen_domains.add(primary_domain)
        db.add(
            BrandDomain(
                brand_id=brand.id,
                domain=primary_domain,
                domain_type="official_website",
                market_country_code=country,
                verification_status=payload.verification_status,
                is_primary=True,
                created_at=now,
                updated_at=now,
            )
        )

    for dom in payload.domains:
        norm_dom = normalize_domain(dom.domain)
        if norm_dom in seen_domains:
            continue
        seen_domains.add(norm_dom)
        db.add(
            BrandDomain(
                brand_id=brand.id,
                domain=norm_dom,
                domain_type=dom.domain_type,
                market_country_code=(
                    validate_country_code(dom.market_country_code)
                    if dom.market_country_code
                    else None
                ),
                verification_status="unverified",
                is_primary=dom.is_primary and not bool(primary_domain),
                created_at=now,
                updated_at=now,
            )
        )

    record_audit_event(
        db,
        action="admin.brand_created",
        resource_type="brand",
        actor_user_id=actor_user_id,
        resource_id=brand.id,
        metadata={"status": brand.status, "slug": brand.slug},
    )
    db.commit()
    return _hydrate_brand(db, brand)


def update_brand(
    db: Session, *, actor_user_id: uuid.UUID, brand_id: uuid.UUID, payload: BrandUpdateRequest
) -> BrandResponse:
    brand = db.execute(select(Brand).where(Brand.id == brand_id)).scalar_one_or_none()
    if brand is None:
        raise NotFoundException("Brand not found.")

    if payload.name is not None:
        brand.name = payload.name.strip()
        brand.normalized_name = normalize_brand_name(payload.name)
    if payload.description is not None:
        brand.description = payload.description.strip()
    if payload.official_website_url is not None:
        canonical, _, domain = normalize_website_url(payload.official_website_url)
        brand.official_website_url = canonical
        brand.primary_domain = domain
    if payload.headquarters_country_code is not None:
        brand.headquarters_country_code = validate_country_code(payload.headquarters_country_code)
    if payload.logo_url is not None:
        brand.logo_url = payload.logo_url
    if payload.status is not None:
        brand.status = payload.status
    if payload.verification_status is not None:
        brand.verification_status = payload.verification_status

    if payload.industry_ids is not None:
        db.query(BrandIndustry).filter(BrandIndustry.brand_id == brand.id).delete()
        now = datetime.now(UTC)
        for idx, ind_id in enumerate(payload.industry_ids):
            db.add(
                BrandIndustry(
                    brand_id=brand.id,
                    industry_id=ind_id,
                    is_primary=(idx == 0),
                    created_at=now,
                )
            )

    brand.updated_at = datetime.now(UTC)
    record_audit_event(
        db,
        action="admin.brand_updated",
        resource_type="brand",
        actor_user_id=actor_user_id,
        resource_id=brand.id,
        metadata={"status": brand.status},
    )
    db.commit()
    return _hydrate_brand(db, brand)


def preview_brand_merge(
    db: Session, *, source_brand_id: uuid.UUID, target_brand_id: uuid.UUID
) -> BrandMergePreviewResponse:
    if source_brand_id == target_brand_id:
        raise BadRequestException("Cannot merge a brand into itself.")

    source = db.execute(select(Brand).where(Brand.id == source_brand_id)).scalar_one_or_none()
    target = db.execute(select(Brand).where(Brand.id == target_brand_id)).scalar_one_or_none()
    if source is None or target is None:
        raise NotFoundException("Source or target brand not found.")

    blockers: list[str] = []
    if source.status == "merged":
        blockers.append("Source brand has already been merged.")
    if target.status != "approved":
        blockers.append("Target canonical brand must have status 'approved'.")
    if target.merged_into_brand_id is not None:
        blockers.append("Target brand is already merged into another brand.")

    source_comps = db.execute(
        select(Competitor.organization_id, Competitor.organization_market_id).where(
            Competitor.brand_id == source_brand_id,
            Competitor.tracking_status != "archived",
        )
    ).all()
    target_comp_keys = set(
        db.execute(
            select(Competitor.organization_id, Competitor.organization_market_id).where(
                Competitor.brand_id == target_brand_id,
                Competitor.tracking_status != "archived",
            )
        ).all()
    )
    conflicts = sum(1 for key in source_comps if key in target_comp_keys)
    if conflicts > 0:
        blockers.append(
            f"{conflicts} tenant workspace(s) already track both source and target brands in the same market; manual resolution required to preserve private notes."
        )

    affected_sources = int(
        db.execute(
            select(func.count(DataSource.id)).where(DataSource.brand_id == source_brand_id)
        ).scalar_one()
        or 0
    )
    affected_org_brands = int(
        db.execute(
            select(func.count(OrganizationBrand.id)).where(
                OrganizationBrand.brand_id == source_brand_id
            )
        ).scalar_one()
        or 0
    )

    return BrandMergePreviewResponse(
        source_brand_id=source_brand_id,
        target_brand_id=target_brand_id,
        affected_competitors=len(source_comps),
        conflicting_competitors=conflicts,
        affected_data_sources=affected_sources,
        affected_org_brands=affected_org_brands,
        can_merge=(len(blockers) == 0),
        blockers=blockers,
    )


def execute_brand_merge(
    db: Session,
    *,
    actor_user_id: uuid.UUID,
    source_brand_id: uuid.UUID,
    target_brand_id: uuid.UUID,
) -> BrandResponse:
    preview = preview_brand_merge(
        db, source_brand_id=source_brand_id, target_brand_id=target_brand_id
    )
    if not preview.can_merge:
        raise ConflictException("; ".join(preview.blockers))

    now = datetime.now(UTC)
    source = db.execute(select(Brand).where(Brand.id == source_brand_id)).scalar_one()
    target = db.execute(select(Brand).where(Brand.id == target_brand_id)).scalar_one()

    # Re-point non-conflicting references transactionally
    db.execute(
        update(DataSource)
        .where(DataSource.brand_id == source_brand_id)
        .values(brand_id=target_brand_id, updated_at=now)
    )
    db.execute(
        update(Competitor)
        .where(Competitor.brand_id == source_brand_id)
        .values(brand_id=target_brand_id, updated_at=now)
    )
    db.execute(
        update(OrganizationBrand)
        .where(OrganizationBrand.brand_id == source_brand_id)
        .values(brand_id=target_brand_id, updated_at=now)
    )

    # Preserve source brand name as an alias on target if not already present
    existing_alias = db.execute(
        select(BrandAlias).where(
            BrandAlias.brand_id == target_brand_id,
            BrandAlias.normalized_alias == source.normalized_name,
        )
    ).scalar_one_or_none()
    if existing_alias is None and source.normalized_name != target.normalized_name:
        db.add(
            BrandAlias(
                brand_id=target_brand_id,
                alias=source.name,
                normalized_alias=source.normalized_name,
                alias_type="former",
                created_at=now,
            )
        )

    source.status = "merged"
    source.merged_into_brand_id = target_brand_id
    source.updated_at = now

    record_audit_event(
        db,
        action="admin.brand_merged",
        resource_type="brand",
        actor_user_id=actor_user_id,
        resource_id=target_brand_id,
        metadata={"source_brand_id": str(source_brand_id)},
    )
    db.commit()
    return _hydrate_brand(db, target)
