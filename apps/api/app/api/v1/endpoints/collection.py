"""SignalIntel Milestone 04 Data Collection, Products, Price History, Changes & Analytics API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.permissions import require_header_permission
from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings, get_settings
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.data_collection import (
    CollectionJobCreateRequest,
    CollectionSourceRegisterRequest,
    CollectionSourceUpdateRequest,
)
from app.services import collection_service

router = APIRouter(prefix="/collection", tags=["Data Collection"])
DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


# --- Source Management (M04.43) ---


@router.get(
    "/sources", summary="List workspace collection sources with governance & schedule state"
)
async def list_collection_sources(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.SOURCES_READ))],
    competitor_id: uuid.UUID | None = Query(default=None),
) -> dict[str, object]:
    sources = collection_service.list_collection_sources(
        db, tenant=tenant, competitor_id=competitor_id
    )
    return {"success": True, "sources": sources}


@router.post(
    "/sources",
    status_code=status.HTTP_201_CREATED,
    summary="Register a competitor data source through existing governance workflow",
)
async def register_collection_source(
    payload: CollectionSourceRegisterRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.SOURCES_CONFIGURE))
    ],
) -> dict[str, object]:
    res = collection_service.register_collection_source(db, tenant=tenant, payload=payload)
    return {"success": True, **res}


@router.get(
    "/sources/{source_id}", summary="Get details of a registered workspace collection source"
)
async def get_collection_source(
    source_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.SOURCES_READ))],
) -> dict[str, object]:
    sources = collection_service.list_collection_sources(db, tenant=tenant)
    match = next(
        (s for s in sources if s["id"] == str(source_id) or s["source_id"] == str(source_id)),
        None,
    )
    if match is None:
        from app.core.exceptions import NotFoundException

        raise NotFoundException("Collection source not found.")
    return {"success": True, "source": match}


@router.patch("/sources/{source_id}", summary="Update collection source frequency or pause/resume")
async def update_collection_source(
    source_id: Annotated[uuid.UUID, Path()],
    payload: CollectionSourceUpdateRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.SOURCES_CONFIGURE))
    ],
) -> dict[str, object]:
    res = collection_service.update_collection_source(
        db, tenant=tenant, subscription_id=source_id, payload=payload
    )
    return {"success": True, "source": res}


@router.delete("/sources/{source_id}", summary="Revoke a workspace collection source subscription")
async def revoke_collection_source(
    source_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.SOURCES_CONFIGURE))
    ],
) -> dict[str, object]:
    res = collection_service.revoke_collection_source(db, tenant=tenant, subscription_id=source_id)
    return {"success": True, "source": res}


# --- Collection Jobs (M04.44 - M04.45) ---


@router.post(
    "/jobs",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Trigger an authorized manual data collection job",
)
async def create_collection_job(
    payload: CollectionJobCreateRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.SOURCES_CONFIGURE))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    job = collection_service.create_collection_job(
        db,
        organization_id=tenant.organization_id,
        actor_user_id=tenant.user.id,
        payload=payload,
        settings=settings,
    )
    return {"success": True, "job": job.model_dump(mode="json")}


@router.get("/jobs", summary="List workspace data collection jobs with filters & pagination")
async def list_collection_jobs(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.SOURCES_READ))],
    settings: SettingsDep,
    competitor_id: uuid.UUID | None = Query(default=None),
    job_status: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    capped = min(page_size, settings.max_page_size)
    jobs, total = collection_service.list_collection_jobs(
        db,
        tenant=tenant,
        competitor_id=competitor_id,
        status_filter=job_status,
        page=page,
        page_size=capped,
    )
    return {
        "success": True,
        "jobs": [j.model_dump(mode="json") for j in jobs],
        "pagination": {"page": page, "page_size": capped, "total": total},
    }


@router.get("/jobs/{job_id}", summary="Get live progress and details for a collection job")
async def get_collection_job(
    job_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.SOURCES_READ))],
) -> dict[str, object]:
    job = collection_service.get_collection_job(db, tenant=tenant, job_id=job_id)
    return {"success": True, "job": job.model_dump(mode="json")}


@router.post("/jobs/{job_id}/cancel", summary="Cancel a queued or running collection job")
async def cancel_collection_job(
    job_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.SOURCES_CONFIGURE))
    ],
) -> dict[str, object]:
    job = collection_service.cancel_collection_job(db, tenant=tenant, job_id=job_id)
    return {"success": True, "job": job.model_dump(mode="json")}


# --- Products & Price History (M04.46 - M04.47) ---


@router.get(
    "/competitors/{competitor_id}/products",
    summary="List normalized products and services observed for a competitor",
)
async def list_competitor_products(
    competitor_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_READ))
    ],
    settings: SettingsDep,
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    capped = min(page_size, settings.max_page_size)
    items, total = collection_service.list_competitor_products(
        db,
        tenant=tenant,
        competitor_id=competitor_id,
        search=search,
        page=page,
        page_size=capped,
    )
    return {
        "success": True,
        "products": [p.model_dump(mode="json") for p in items],
        "pagination": {"page": page, "page_size": capped, "total": total},
    }


@router.get(
    "/products", summary="List all normalized products/services across workspace competitors"
)
async def list_all_workspace_products(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_READ))
    ],
    settings: SettingsDep,
    competitor_id: uuid.UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    capped = min(page_size, settings.max_page_size)
    items, total = collection_service.list_competitor_products(
        db,
        tenant=tenant,
        competitor_id=competitor_id,
        search=search,
        page=page,
        page_size=capped,
    )
    return {
        "success": True,
        "products": [p.model_dump(mode="json") for p in items],
        "pagination": {"page": page, "page_size": capped, "total": total},
    }


@router.get("/products/{product_id}", summary="Get normalized product details and variants")
async def get_product_detail(
    product_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_READ))
    ],
) -> dict[str, object]:
    detail = collection_service.get_product_detail(db, tenant=tenant, product_id=product_id)
    return {"success": True, **detail}


@router.get("/products/{product_id}/history", summary="Get historical product snapshots")
async def get_product_history(
    product_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_READ))
    ],
) -> dict[str, object]:
    snaps = collection_service.get_product_history(db, tenant=tenant, product_id=product_id)
    return {"success": True, "snapshots": snaps}


@router.get("/products/{product_id}/prices", summary="Get latest & historical price snapshots")
async def get_product_prices(
    product_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_READ))
    ],
    currency: str | None = Query(default=None, max_length=3),
    variant_id: uuid.UUID | None = Query(default=None),
) -> dict[str, object]:
    data = collection_service.get_product_price_history(
        db, tenant=tenant, product_id=product_id, currency=currency, variant_id=variant_id
    )
    return {"success": True, **data}


@router.get(
    "/products/{product_id}/price-history",
    summary="Get chronological price history with min/max/change analytics",
)
async def get_product_price_history(
    product_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_READ))
    ],
    currency: str | None = Query(default=None, max_length=3),
    variant_id: uuid.UUID | None = Query(default=None),
) -> dict[str, object]:
    data = collection_service.get_product_price_history(
        db, tenant=tenant, product_id=product_id, currency=currency, variant_id=variant_id
    )
    return {"success": True, **data}


# --- Change Events Feed (M04.48) ---


@router.get("/changes", summary="List detected competitor change events with filters & pagination")
async def list_detected_changes(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
    settings: SettingsDep,
    competitor_id: uuid.UUID | None = Query(default=None),
    event_type: str | None = Query(default=None),
    product_id: uuid.UUID | None = Query(default=None),
    verification_status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    capped = min(page_size, settings.max_page_size)
    changes, total = collection_service.list_detected_changes(
        db,
        tenant=tenant,
        competitor_id=competitor_id,
        event_type=event_type,
        product_id=product_id,
        verification_status=verification_status,
        page=page,
        page_size=capped,
    )
    return {
        "success": True,
        "changes": [c.model_dump(mode="json") for c in changes],
        "pagination": {"page": page, "page_size": capped, "total": total},
    }


@router.get("/changes/{change_id}", summary="Get details and Gemini interpretation for a change")
async def get_detected_change(
    change_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    ch = collection_service.get_detected_change(db, tenant=tenant, change_id=change_id)
    return {"success": True, "change": ch.model_dump(mode="json")}


# --- Collection Analytics (M04.49) ---


@router.get("/analytics/overview", summary="Workspace-wide data collection analytics overview")
async def get_collection_analytics_overview(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    data = collection_service.get_collection_analytics_overview(db, tenant=tenant)
    return {"success": True, "analytics": data}


@router.get(
    "/analytics/competitors/{competitor_id}",
    summary="Per-competitor data collection analytics",
)
async def get_competitor_collection_analytics(
    competitor_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    data = collection_service.get_collection_analytics_overview(
        db, tenant=tenant, competitor_id=competitor_id
    )
    return {"success": True, "analytics": data}
