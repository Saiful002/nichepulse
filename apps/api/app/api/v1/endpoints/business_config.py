"""Tenant-scoped Business Profile, Own Brands, and Markets endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.permissions import require_header_permission
from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings, get_settings
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.business_config import (
    BusinessProfileUpsertRequest,
    OrganizationBrandCreateRequest,
    OrganizationBrandUpdateRequest,
    OrganizationMarketCreateRequest,
    OrganizationMarketUpdateRequest,
)
from app.services import business_profile_service

router = APIRouter(tags=["Business Profile, Brands & Markets"])
DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


# --- Business Profile ---


@router.get("/business-profile", summary="Get workspace business profile")
async def get_business_profile(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.BUSINESS_PROFILE_READ))
    ],
) -> dict[str, object]:
    profile = business_profile_service.get_business_profile(db, tenant=tenant)
    return {"success": True, "business_profile": profile.model_dump() if profile else None}


@router.put("/business-profile", summary="Create or update workspace business profile")
async def put_business_profile(
    payload: BusinessProfileUpsertRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.BUSINESS_PROFILE_UPDATE))
    ],
) -> dict[str, object]:
    profile = business_profile_service.upsert_business_profile(db, tenant=tenant, payload=payload)
    return {"success": True, "business_profile": profile.model_dump()}


@router.get("/business-profile/completeness", summary="Get business profile completeness score")
async def get_business_profile_completeness(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.BUSINESS_PROFILE_READ))
    ],
) -> dict[str, object]:
    comp = business_profile_service.compute_business_profile_completeness(db, tenant=tenant)
    return {"success": True, "completeness": comp.model_dump()}


# --- Own Brands ---


@router.get("/organization-brands", summary="List workspace own brands")
async def list_own_brands(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.ORGANIZATION_BRANDS_READ))
    ],
    include_archived: bool = Query(default=False),
) -> dict[str, object]:
    brands = business_profile_service.list_organization_brands(
        db, tenant=tenant, include_archived=include_archived
    )
    return {"success": True, "organization_brands": [b.model_dump() for b in brands]}


@router.post(
    "/organization-brands",
    status_code=status.HTTP_201_CREATED,
    summary="Add workspace own brand",
)
async def create_own_brand(
    payload: OrganizationBrandCreateRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.ORGANIZATION_BRANDS_MANAGE))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    brand = business_profile_service.create_organization_brand(
        db, tenant=tenant, payload=payload, settings=settings
    )
    return {"success": True, "organization_brand": brand.model_dump()}


@router.patch("/organization-brands/{org_brand_id}", summary="Update workspace own brand")
async def update_own_brand(
    org_brand_id: Annotated[uuid.UUID, Path()],
    payload: OrganizationBrandUpdateRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.ORGANIZATION_BRANDS_MANAGE))
    ],
) -> dict[str, object]:
    brand = business_profile_service.update_organization_brand(
        db, tenant=tenant, org_brand_id=org_brand_id, payload=payload
    )
    return {"success": True, "organization_brand": brand.model_dump()}


@router.post("/organization-brands/{org_brand_id}/set-primary", summary="Set primary own brand")
async def set_primary_own_brand(
    org_brand_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.ORGANIZATION_BRANDS_MANAGE))
    ],
) -> dict[str, object]:
    brand = business_profile_service.set_primary_organization_brand(
        db, tenant=tenant, org_brand_id=org_brand_id
    )
    return {"success": True, "organization_brand": brand.model_dump()}


@router.post("/organization-brands/{org_brand_id}/archive", summary="Archive own brand")
async def archive_own_brand(
    org_brand_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.ORGANIZATION_BRANDS_MANAGE))
    ],
) -> dict[str, object]:
    brand = business_profile_service.archive_organization_brand(
        db, tenant=tenant, org_brand_id=org_brand_id
    )
    return {"success": True, "organization_brand": brand.model_dump()}


# --- Markets ---


@router.get("/markets", summary="List workspace markets")
async def list_markets(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.MARKETS_READ))],
    include_archived: bool = Query(default=False),
) -> dict[str, object]:
    markets = business_profile_service.list_markets(
        db, tenant=tenant, include_archived=include_archived
    )
    return {"success": True, "markets": [m.model_dump() for m in markets]}


@router.post("/markets", status_code=status.HTTP_201_CREATED, summary="Add workspace market")
async def create_market(
    payload: OrganizationMarketCreateRequest,
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.MARKETS_MANAGE))],
    settings: SettingsDep,
) -> dict[str, object]:
    market = business_profile_service.create_market(
        db, tenant=tenant, payload=payload, settings=settings
    )
    return {"success": True, "market": market.model_dump()}


@router.patch("/markets/{market_id}", summary="Update workspace market")
async def update_market(
    market_id: Annotated[uuid.UUID, Path()],
    payload: OrganizationMarketUpdateRequest,
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.MARKETS_MANAGE))],
) -> dict[str, object]:
    market = business_profile_service.update_market(
        db, tenant=tenant, market_id=market_id, payload=payload
    )
    return {"success": True, "market": market.model_dump()}


@router.post("/markets/{market_id}/set-primary", summary="Set primary workspace market")
async def set_primary_market(
    market_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.MARKETS_MANAGE))],
) -> dict[str, object]:
    market = business_profile_service.set_primary_market(db, tenant=tenant, market_id=market_id)
    return {"success": True, "market": market.model_dump()}


@router.post("/markets/{market_id}/archive", summary="Archive workspace market")
async def archive_market(
    market_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.MARKETS_MANAGE))],
) -> dict[str, object]:
    market = business_profile_service.archive_market(db, tenant=tenant, market_id=market_id)
    return {"success": True, "market": market.model_dump()}
