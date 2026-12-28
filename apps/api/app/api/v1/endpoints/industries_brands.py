"""Global Industry Directory and Approved Brand Directory read endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.dependencies.auth import VerifiedAuthDep
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.services import brand_service, industry_service

router = APIRouter(tags=["Industries & Brands"])
DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("/industries", summary="List active industries")
async def list_industries(
    db: DbDep,
    _: VerifiedAuthDep,
    search: str | None = Query(default=None, max_length=120),
    parent_id: uuid.UUID | None = Query(default=None),
) -> dict[str, object]:
    items = industry_service.list_industries(db, search=search, parent_id=parent_id)
    return {"success": True, "industries": [i.model_dump() for i in items]}


@router.get("/industries/tree", summary="Retrieve hierarchical active industry tree")
async def get_industry_tree(db: DbDep, _: VerifiedAuthDep) -> dict[str, object]:
    tree = industry_service.get_industry_tree(db)
    return {"success": True, "tree": [node.model_dump() for node in tree]}


@router.get("/industries/{industry_id}", summary="Get active industry detail")
async def get_industry(
    industry_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    _: VerifiedAuthDep,
) -> dict[str, object]:
    ind = industry_service.get_industry(db, industry_id=industry_id)
    return {"success": True, "industry": ind.model_dump()}


@router.get("/brands", summary="List approved global brands with filtering and pagination")
async def list_brands(
    db: DbDep,
    _: VerifiedAuthDep,
    settings: SettingsDep,
    search: str | None = Query(default=None, max_length=120),
    domain: str | None = Query(default=None, max_length=255),
    industry_id: uuid.UUID | None = Query(default=None),
    country_code: str | None = Query(default=None, max_length=2),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    capped_size = min(page_size, settings.max_page_size)
    brands, total = brand_service.list_brands(
        db,
        search=search,
        domain=domain,
        industry_id=industry_id,
        country_code=country_code,
        status_filter="approved",
        page=page,
        page_size=capped_size,
    )
    return {
        "success": True,
        "brands": [b.model_dump() for b in brands],
        "pagination": {"page": page, "page_size": capped_size, "total": total},
    }


@router.get("/brands/search", summary="Search approved brands and duplicate candidates")
async def search_brands(
    db: DbDep,
    _: VerifiedAuthDep,
    q: str = Query(..., min_length=1, max_length=120),
    website_url: str | None = Query(default=None, max_length=512),
) -> dict[str, object]:
    brands, total = brand_service.list_brands(
        db, search=q, status_filter="approved", page=1, page_size=20
    )
    candidates = brand_service.find_duplicate_candidates(db, name=q, website_url=website_url)
    return {
        "success": True,
        "brands": [b.model_dump() for b in brands],
        "duplicate_candidates": [c.model_dump() for c in candidates],
        "total": total,
    }


@router.get("/brands/{brand_id}", summary="Get approved global brand detail")
async def get_brand(
    brand_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    _: VerifiedAuthDep,
) -> dict[str, object]:
    brand = brand_service.get_brand(db, brand_id=brand_id, approved_only=True)
    return {"success": True, "brand": brand.model_dump()}
