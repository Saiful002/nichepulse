"""Platform-Administrator endpoints for Industries, Global Brands, Data Sources & Review Queue."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext
from app.api.dependencies.permissions import require_platform_permission
from app.core.config import Settings, get_settings
from app.core.permissions import PlatformPermission
from app.db.session import get_db
from app.schemas.industry_brand import (
    BrandCreateRequest,
    BrandMergeRequest,
    BrandUpdateRequest,
    IndustryCreateRequest,
    IndustryUpdateRequest,
)
from app.schemas.source_monitoring import (
    DataSourceCreateRequest,
    DataSourceUpdateRequest,
    ReviewRequestDecision,
    SourcePolicyCreateRequest,
)
from app.services import brand_service, industry_service, source_service

router = APIRouter(prefix="/admin", tags=["Platform Administration"])
DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


# --- Admin Industries ---


@router.get("/industries", summary="Admin: list all industries including archived")
async def admin_list_industries(
    db: DbDep,
    _: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.INDUSTRIES_MANAGE))
    ],
    search: str | None = Query(default=None),
    include_archived: bool = Query(default=True),
) -> dict[str, object]:
    items = industry_service.list_industries(db, search=search, include_archived=include_archived)
    return {"success": True, "industries": [i.model_dump() for i in items]}


@router.post("/industries", status_code=status.HTTP_201_CREATED, summary="Admin: create industry")
async def admin_create_industry(
    payload: IndustryCreateRequest,
    db: DbDep,
    auth: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.INDUSTRIES_MANAGE))
    ],
) -> dict[str, object]:
    ind = industry_service.create_industry(
        db,
        actor_user_id=auth.user.id,
        name=payload.name,
        description=payload.description,
        parent_id=payload.parent_id,
        sort_order=payload.sort_order,
    )
    return {"success": True, "industry": ind.model_dump()}


@router.patch("/industries/{industry_id}", summary="Admin: update industry")
async def admin_update_industry(
    industry_id: Annotated[uuid.UUID, Path()],
    payload: IndustryUpdateRequest,
    db: DbDep,
    auth: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.INDUSTRIES_MANAGE))
    ],
) -> dict[str, object]:
    ind = industry_service.update_industry(
        db,
        actor_user_id=auth.user.id,
        industry_id=industry_id,
        name=payload.name,
        description=payload.description,
        parent_id=payload.parent_id,
        parent_provided=("parent_id" in payload.model_fields_set),
        sort_order=payload.sort_order,
        status=payload.status,
    )
    return {"success": True, "industry": ind.model_dump()}


@router.post("/industries/{industry_id}/archive", summary="Admin: archive industry")
async def admin_archive_industry(
    industry_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    auth: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.INDUSTRIES_MANAGE))
    ],
) -> dict[str, object]:
    ind = industry_service.archive_industry(db, actor_user_id=auth.user.id, industry_id=industry_id)
    return {"success": True, "industry": ind.model_dump()}


# --- Admin Brands ---


@router.get("/brands", summary="Admin: list all global brands across statuses")
async def admin_list_brands(
    db: DbDep,
    _: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.GLOBAL_BRANDS_MANAGE))
    ],
    search: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    brands, total = brand_service.list_brands(
        db, search=search, status_filter=status_filter, page=page, page_size=page_size
    )
    return {
        "success": True,
        "brands": [b.model_dump() for b in brands],
        "pagination": {"page": page, "page_size": page_size, "total": total},
    }


@router.post("/brands", status_code=status.HTTP_201_CREATED, summary="Admin: create global brand")
async def admin_create_brand(
    payload: BrandCreateRequest,
    db: DbDep,
    auth: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.GLOBAL_BRANDS_MANAGE))
    ],
) -> dict[str, object]:
    brand = brand_service.create_brand(db, actor_user_id=auth.user.id, payload=payload)
    return {"success": True, "brand": brand.model_dump()}


@router.patch("/brands/{brand_id}", summary="Admin: update global brand")
async def admin_update_brand(
    brand_id: Annotated[uuid.UUID, Path()],
    payload: BrandUpdateRequest,
    db: DbDep,
    auth: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.GLOBAL_BRANDS_MANAGE))
    ],
) -> dict[str, object]:
    brand = brand_service.update_brand(
        db, actor_user_id=auth.user.id, brand_id=brand_id, payload=payload
    )
    return {"success": True, "brand": brand.model_dump()}


@router.post("/brands/{brand_id}/merge-preview", summary="Admin: preview controlled brand merge")
async def admin_merge_preview(
    brand_id: Annotated[uuid.UUID, Path()],
    payload: BrandMergeRequest,
    db: DbDep,
    _: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.GLOBAL_BRANDS_MANAGE))
    ],
) -> dict[str, object]:
    preview = brand_service.preview_brand_merge(
        db, source_brand_id=brand_id, target_brand_id=payload.target_brand_id
    )
    return {"success": True, "preview": preview.model_dump()}


@router.post("/brands/{brand_id}/merge", summary="Admin: execute controlled brand merge")
async def admin_merge_brand(
    brand_id: Annotated[uuid.UUID, Path()],
    payload: BrandMergeRequest,
    db: DbDep,
    auth: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.GLOBAL_BRANDS_MANAGE))
    ],
) -> dict[str, object]:
    target = brand_service.execute_brand_merge(
        db,
        actor_user_id=auth.user.id,
        source_brand_id=brand_id,
        target_brand_id=payload.target_brand_id,
    )
    return {"success": True, "brand": target.model_dump()}


# --- Admin Data Sources & Policies ---


@router.get("/data-sources", summary="Admin: list all global data sources")
async def admin_list_data_sources(
    db: DbDep,
    _: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.GLOBAL_SOURCES_MANAGE))
    ],
    brand_id: uuid.UUID | None = Query(default=None),
    source_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    sources, total = source_service.list_data_sources(
        db,
        brand_id=brand_id,
        source_type=source_type,
        approved_only=False,
        page=page,
        page_size=page_size,
    )
    return {
        "success": True,
        "data_sources": [s.model_dump() for s in sources],
        "pagination": {"page": page, "page_size": page_size, "total": total},
    }


@router.post(
    "/data-sources",
    status_code=status.HTTP_201_CREATED,
    summary="Admin: register a global data source",
)
async def admin_create_data_source(
    payload: DataSourceCreateRequest,
    db: DbDep,
    auth: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.GLOBAL_SOURCES_MANAGE))
    ],
) -> dict[str, object]:
    src = source_service.create_data_source(db, actor_user_id=auth.user.id, payload=payload)
    return {"success": True, "data_source": src.model_dump()}


@router.patch("/data-sources/{data_source_id}", summary="Admin: update a global data source")
async def admin_update_data_source(
    data_source_id: Annotated[uuid.UUID, Path()],
    payload: DataSourceUpdateRequest,
    db: DbDep,
    auth: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.GLOBAL_SOURCES_MANAGE))
    ],
) -> dict[str, object]:
    src = source_service.update_data_source(
        db, actor_user_id=auth.user.id, data_source_id=data_source_id, payload=payload
    )
    return {"success": True, "data_source": src.model_dump()}


@router.post(
    "/data-sources/{data_source_id}/policies",
    status_code=status.HTTP_201_CREATED,
    summary="Admin: record a new versioned source policy review",
)
async def admin_create_source_policy(
    data_source_id: Annotated[uuid.UUID, Path()],
    payload: SourcePolicyCreateRequest,
    db: DbDep,
    auth: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.SOURCE_POLICIES_REVIEW))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    policy = source_service.create_source_policy_version(
        db,
        actor_user_id=auth.user.id,
        data_source_id=data_source_id,
        payload=payload,
        settings=settings,
    )
    return {"success": True, "policy": policy.model_dump()}


# --- Admin Review Queue ---


@router.get("/review-requests", summary="Admin: list submitted brand and source review requests")
async def admin_list_review_requests(
    db: DbDep,
    auth: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.REVIEW_REQUESTS_MANAGE))
    ],
    status_filter: str | None = Query(default=None, alias="status"),
    request_type: str | None = Query(default=None),
) -> dict[str, object]:
    reqs = source_service.admin_list_review_requests(
        db,
        admin_user_id=auth.user.id,
        status_filter=status_filter,
        request_type=request_type,
    )
    return {"success": True, "review_requests": [r.model_dump() for r in reqs]}


@router.post("/review-requests/{request_id}/approve", summary="Admin: approve review request")
async def admin_approve_review_request(
    request_id: Annotated[uuid.UUID, Path()],
    payload: ReviewRequestDecision,
    db: DbDep,
    auth: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.REVIEW_REQUESTS_MANAGE))
    ],
) -> dict[str, object]:
    req = source_service.admin_approve_review_request(
        db,
        admin_user_id=auth.user.id,
        request_id=request_id,
        reviewer_notes=payload.reviewer_notes,
    )
    return {"success": True, "review_request": req.model_dump()}


@router.post("/review-requests/{request_id}/reject", summary="Admin: reject review request")
async def admin_reject_review_request(
    request_id: Annotated[uuid.UUID, Path()],
    payload: ReviewRequestDecision,
    db: DbDep,
    auth: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.REVIEW_REQUESTS_MANAGE))
    ],
) -> dict[str, object]:
    req = source_service.admin_reject_review_request(
        db,
        admin_user_id=auth.user.id,
        request_id=request_id,
        reviewer_notes=payload.reviewer_notes,
    )
    return {"success": True, "review_request": req.model_dump()}


# --- Admin Gemini Discovery Capability Diagnostics (M03E.10) ---


@router.get(
    "/discovery/gemini-diagnostics",
    summary="Admin: inspect Gemini API, model, and search-grounding readiness",
)
async def admin_gemini_diagnostics(
    auth: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.GLOBAL_SOURCES_MANAGE))
    ],
    settings: SettingsDep,
    live_probe: bool = Query(default=False),
) -> dict[str, object]:
    from app.services.gemini_service import GeminiService

    diag = GeminiService(settings).diagnose_capabilities(run_live_probe=live_probe)
    return {"success": True, "diagnostics": diag}
