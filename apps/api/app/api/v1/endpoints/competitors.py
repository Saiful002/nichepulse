"""Tenant-scoped Competitor management, AI discovery, lifecycle, and monitoring endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.permissions import require_header_permission
from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings, get_settings
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.business_config import CompetitorCreateRequest, CompetitorUpdateRequest
from app.schemas.competitor_discovery import DiscoveryJobCreateRequest
from app.schemas.source_monitoring import CompetitorMonitoringPutRequest
from app.services import competitor_discovery_service, competitor_service, monitoring_service

router = APIRouter(prefix="/competitors", tags=["Competitors"])
DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("", summary="List workspace competitors with search, filters, and pagination")
async def list_competitors(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_READ))
    ],
    settings: SettingsDep,
    search: str | None = Query(default=None, max_length=120),
    competitor_type: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    market_id: uuid.UUID | None = Query(default=None),
    tracking_status: str | None = Query(default=None),
    addition_method: str | None = Query(default=None),
    min_relevance_score: int | None = Query(default=None, ge=0, le=100),
    include_archived: bool = Query(default=False),
    sort_by: str = Query(default="created_at"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    capped_size = min(page_size, settings.max_page_size)
    items, total = competitor_service.list_competitors(
        db,
        tenant=tenant,
        search=search,
        competitor_type=competitor_type,
        priority=priority,
        market_id=market_id,
        tracking_status=tracking_status,
        addition_method=addition_method,
        min_relevance_score=min_relevance_score,
        include_archived=include_archived,
        sort_by=sort_by,
        page=page,
        page_size=capped_size,
    )
    cap = competitor_service.get_workspace_competitor_capacity(
        db, organization_id=tenant.organization_id, settings=settings
    )
    return {
        "success": True,
        "competitors": [c.model_dump() for c in items],
        "pagination": {"page": page, "page_size": capped_size, "total": total},
        "limits": {
            "max_active_competitors": cap.max_total_competitors,
            "max_auto_competitors": cap.max_auto_competitors,
            "active_total_competitors": cap.active_total_competitors,
            "active_manual_competitors": cap.active_manual_competitors,
            "active_auto_competitors": cap.active_auto_competitors,
            "available_total_slots": cap.available_total_slots,
            "available_auto_slots": cap.available_auto_slots,
        },
    }


@router.post("", status_code=status.HTTP_201_CREATED, summary="Add a competitor to workspace")
async def create_competitor(
    payload: CompetitorCreateRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_CREATE))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    comp = competitor_service.create_competitor(
        db, tenant=tenant, payload=payload, settings=settings
    )
    return {"success": True, "competitor": comp.model_dump()}


# --- AI-Powered Automatic Competitor Discovery (registered BEFORE /{competitor_id}) ---


@router.get(
    "/discovery/availability",
    tags=["Competitor Discovery"],
    summary="Check workspace capacity and readiness for AI competitor discovery",
)
async def get_discovery_availability(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_READ))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    avail = competitor_discovery_service.get_discovery_availability(
        db, tenant=tenant, settings=settings
    )
    return {"success": True, **avail.model_dump()}


@router.post(
    "/discovery/jobs",
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Competitor Discovery"],
    summary="Start an asynchronous AI competitor discovery job",
)
async def create_discovery_job(
    payload: DiscoveryJobCreateRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_CREATE))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    accepted = competitor_discovery_service.create_discovery_job(
        db, tenant=tenant, payload=payload, settings=settings
    )
    return {"success": True, **accepted.model_dump()}


@router.get(
    "/discovery/jobs",
    tags=["Competitor Discovery"],
    summary="List workspace competitor discovery job history",
)
async def list_discovery_jobs(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_READ))
    ],
    settings: SettingsDep,
    job_status: str | None = Query(default=None, alias="status"),
    market_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    capped_size = min(page_size, settings.max_page_size)
    jobs, total = competitor_discovery_service.list_discovery_jobs(
        db,
        tenant=tenant,
        status_filter=job_status,
        market_id=market_id,
        page=page,
        page_size=capped_size,
    )
    return {
        "success": True,
        "jobs": [j.model_dump() for j in jobs],
        "pagination": {"page": page, "page_size": capped_size, "total": total},
    }


@router.get(
    "/discovery/jobs/{job_id}",
    tags=["Competitor Discovery"],
    summary="Get real-time status and stage progress of a discovery job",
)
async def get_discovery_job_status(
    job_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_READ))
    ],
) -> dict[str, object]:
    status_res = competitor_discovery_service.get_discovery_job_status(
        db, tenant=tenant, job_id=job_id
    )
    return {"success": True, **status_res.model_dump()}


@router.get(
    "/discovery/jobs/{job_id}/results",
    tags=["Competitor Discovery"],
    summary="Get complete results, added/skipped candidates, and evidence for a discovery job",
)
async def get_discovery_job_results(
    job_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_READ))
    ],
) -> dict[str, object]:
    results = competitor_discovery_service.get_discovery_job_results(
        db, tenant=tenant, job_id=job_id
    )
    return {"success": True, **results.model_dump()}


@router.post(
    "/discovery/jobs/{job_id}/cancel",
    tags=["Competitor Discovery"],
    summary="Cancel an active discovery job before final competitor persistence",
)
async def cancel_discovery_job(
    job_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_CREATE))
    ],
) -> dict[str, object]:
    cancelled = competitor_discovery_service.cancel_discovery_job(db, tenant=tenant, job_id=job_id)
    return {"success": True, **cancelled.model_dump()}


# --- Dynamic Competitor Routes ---


@router.get("/{competitor_id}", summary="Get competitor details")
async def get_competitor(
    competitor_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_READ))
    ],
) -> dict[str, object]:
    comp = competitor_service.get_competitor(db, tenant=tenant, competitor_id=competitor_id)
    return {"success": True, "competitor": comp.model_dump()}


@router.get(
    "/{competitor_id}/discovery-details",
    tags=["Competitor Discovery"],
    summary="Get AI discovery relevance breakdown and supporting evidence for a competitor",
)
async def get_competitor_discovery_details(
    competitor_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_READ))
    ],
) -> dict[str, object]:
    details = competitor_discovery_service.get_competitor_discovery_details(
        db, tenant=tenant, competitor_id=competitor_id
    )
    return {"success": True, "discovery_details": details.model_dump()}


@router.patch("/{competitor_id}", summary="Update competitor configuration")
async def update_competitor(
    competitor_id: Annotated[uuid.UUID, Path()],
    payload: CompetitorUpdateRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_UPDATE))
    ],
) -> dict[str, object]:
    comp = competitor_service.update_competitor(
        db, tenant=tenant, competitor_id=competitor_id, payload=payload
    )
    return {"success": True, "competitor": comp.model_dump()}


@router.post("/{competitor_id}/pause", summary="Pause competitor tracking configuration")
async def pause_competitor(
    competitor_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_UPDATE))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    comp = competitor_service.transition_competitor_status(
        db, tenant=tenant, competitor_id=competitor_id, action="pause", settings=settings
    )
    return {"success": True, "competitor": comp.model_dump()}


@router.post("/{competitor_id}/resume", summary="Resume paused competitor configuration")
async def resume_competitor(
    competitor_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_UPDATE))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    comp = competitor_service.transition_competitor_status(
        db, tenant=tenant, competitor_id=competitor_id, action="resume", settings=settings
    )
    return {"success": True, "competitor": comp.model_dump()}


@router.post("/{competitor_id}/archive", summary="Archive competitor configuration")
async def archive_competitor(
    competitor_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_ARCHIVE))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    comp = competitor_service.transition_competitor_status(
        db, tenant=tenant, competitor_id=competitor_id, action="archive", settings=settings
    )
    return {"success": True, "competitor": comp.model_dump()}


@router.post("/{competitor_id}/restore", summary="Restore archived competitor configuration")
async def restore_competitor(
    competitor_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.COMPETITORS_UPDATE))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    comp = competitor_service.transition_competitor_status(
        db, tenant=tenant, competitor_id=competitor_id, action="restore", settings=settings
    )
    return {"success": True, "competitor": comp.model_dump()}


# --- Per-Competitor Monitoring Overrides ---


@router.get("/{competitor_id}/monitoring", summary="Get effective monitoring config for competitor")
async def get_competitor_monitoring(
    competitor_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.MONITORING_READ))
    ],
) -> dict[str, object]:
    items = monitoring_service.get_effective_competitor_monitoring(
        db, tenant=tenant, competitor_id=competitor_id
    )
    return {"success": True, "monitoring": [m.model_dump() for m in items]}


@router.put("/{competitor_id}/monitoring", summary="Set per-competitor monitoring overrides")
async def put_competitor_monitoring(
    competitor_id: Annotated[uuid.UUID, Path()],
    payload: CompetitorMonitoringPutRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.MONITORING_UPDATE))
    ],
) -> dict[str, object]:
    items = monitoring_service.put_competitor_monitoring_overrides(
        db, tenant=tenant, competitor_id=competitor_id, items=payload.overrides
    )
    return {"success": True, "monitoring": [m.model_dump() for m in items]}


@router.delete(
    "/{competitor_id}/monitoring",
    summary="Reset competitor monitoring overrides back to workspace defaults",
)
async def reset_competitor_monitoring(
    competitor_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.MONITORING_UPDATE))
    ],
) -> dict[str, object]:
    items = monitoring_service.reset_competitor_monitoring_overrides(
        db, tenant=tenant, competitor_id=competitor_id
    )
    return {"success": True, "monitoring": [m.model_dump() for m in items]}
