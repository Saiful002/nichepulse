"""Data Sources, Source Subscriptions, Review Requests, Monitoring, and Onboarding endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import VerifiedAuthDep
from app.api.dependencies.permissions import require_header_permission
from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundException
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.source_monitoring import (
    MonitoringPreferencesPutRequest,
    OnboardingStepUpdateRequest,
    ReviewRequestCreate,
    SourceSubscriptionCreateRequest,
    SourceSubscriptionUpdateRequest,
)
from app.services import monitoring_service, source_service

router = APIRouter(tags=["Data Sources, Monitoring & Onboarding"])
DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


# --- Approved Global Data Sources (Read-only for customers) ---


@router.get("/data-sources", summary="List approved global data sources")
async def list_data_sources(
    db: DbDep,
    _: VerifiedAuthDep,
    settings: SettingsDep,
    brand_id: uuid.UUID | None = Query(default=None),
    source_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    capped_size = min(page_size, settings.max_page_size)
    sources, total = source_service.list_data_sources(
        db,
        brand_id=brand_id,
        source_type=source_type,
        approved_only=True,
        page=page,
        page_size=capped_size,
    )
    return {
        "success": True,
        "data_sources": [s.model_dump() for s in sources],
        "pagination": {"page": page, "page_size": capped_size, "total": total},
    }


@router.get("/data-sources/{data_source_id}", summary="Get approved global data source detail")
async def get_data_source(
    data_source_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    _: VerifiedAuthDep,
) -> dict[str, object]:
    src = source_service.get_data_source(db, data_source_id=data_source_id, approved_only=True)
    return {"success": True, "data_source": src.model_dump()}


# --- Workspace Source Subscriptions ---


@router.get("/source-subscriptions", summary="List workspace source subscriptions")
async def list_source_subscriptions(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.SOURCES_READ))],
    competitor_id: uuid.UUID | None = Query(default=None),
) -> dict[str, object]:
    subs = source_service.list_source_subscriptions(db, tenant=tenant, competitor_id=competitor_id)
    return {"success": True, "source_subscriptions": [s.model_dump() for s in subs]}


@router.post(
    "/source-subscriptions",
    status_code=status.HTTP_201_CREATED,
    summary="Configure an approved global data source for this workspace",
)
async def create_source_subscription(
    payload: SourceSubscriptionCreateRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.SOURCES_CONFIGURE))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    sub = source_service.create_source_subscription(
        db, tenant=tenant, payload=payload, settings=settings
    )
    return {"success": True, "source_subscription": sub.model_dump()}


@router.patch("/source-subscriptions/{subscription_id}", summary="Update source subscription")
async def update_source_subscription(
    subscription_id: Annotated[uuid.UUID, Path()],
    payload: SourceSubscriptionUpdateRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.SOURCES_CONFIGURE))
    ],
) -> dict[str, object]:
    sub = source_service.update_source_subscription(
        db, tenant=tenant, subscription_id=subscription_id, payload=payload
    )
    return {"success": True, "source_subscription": sub.model_dump()}


@router.delete(
    "/source-subscriptions/{subscription_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a workspace source subscription",
)
async def delete_source_subscription(
    subscription_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.SOURCES_CONFIGURE))
    ],
) -> Response:
    source_service.delete_source_subscription(db, tenant=tenant, subscription_id=subscription_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/source-subscriptions/{subscription_id}/eligibility",
    summary="Evaluate deterministic policy eligibility for a configured source subscription",
)
async def get_subscription_eligibility(
    subscription_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.SOURCES_READ))],
) -> dict[str, object]:
    elig = source_service.check_subscription_eligibility(
        db, tenant=tenant, subscription_id=subscription_id
    )
    return {"success": True, "eligibility": elig.model_dump()}


# --- Customer Review Requests ---


@router.get("/review-requests", summary="List workspace review requests")
async def list_review_requests(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.SOURCES_READ))],
) -> dict[str, object]:
    reqs = source_service.list_tenant_review_requests(db, tenant=tenant)
    return {"success": True, "review_requests": [r.model_dump() for r in reqs]}


@router.post(
    "/review-requests",
    status_code=status.HTTP_201_CREATED,
    summary="Submit a private brand or custom data source review request",
)
async def create_review_request(
    payload: ReviewRequestCreate,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.SOURCES_REQUEST))
    ],
) -> dict[str, object]:
    req = source_service.create_review_request(db, tenant=tenant, payload=payload)
    return {"success": True, "review_request": req.model_dump()}


@router.get("/review-requests/{request_id}", summary="Get workspace review request detail")
async def get_review_request(
    request_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.SOURCES_READ))],
) -> dict[str, object]:
    reqs = source_service.list_tenant_review_requests(db, tenant=tenant)
    match = next((r for r in reqs if r.id == request_id), None)
    if match is None:
        raise NotFoundException("Review request not found.")
    return {"success": True, "review_request": match.model_dump()}


@router.post("/review-requests/{request_id}/cancel", summary="Cancel a pending review request")
async def cancel_review_request(
    request_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.SOURCES_REQUEST))
    ],
) -> dict[str, object]:
    req = source_service.cancel_tenant_review_request(db, tenant=tenant, request_id=request_id)
    return {"success": True, "review_request": req.model_dump()}


# --- Intelligence Categories & Monitoring ---


@router.get("/intelligence-categories", summary="List active reference intelligence categories")
async def list_intelligence_categories(db: DbDep, _: VerifiedAuthDep) -> dict[str, object]:
    cats = monitoring_service.list_intelligence_categories(db)
    return {"success": True, "categories": [c.model_dump() for c in cats]}


@router.get("/monitoring/preferences", summary="Get workspace monitoring preferences")
async def get_monitoring_preferences(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.MONITORING_READ))
    ],
) -> dict[str, object]:
    prefs = monitoring_service.get_workspace_monitoring_preferences(db, tenant=tenant)
    return {"success": True, "preferences": [p.model_dump() for p in prefs]}


@router.put("/monitoring/preferences", summary="Update workspace monitoring preferences")
async def put_monitoring_preferences(
    payload: MonitoringPreferencesPutRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.MONITORING_UPDATE))
    ],
) -> dict[str, object]:
    prefs = monitoring_service.put_workspace_monitoring_preferences(
        db, tenant=tenant, items=payload.preferences
    )
    return {"success": True, "preferences": [p.model_dump() for p in prefs]}


@router.get("/monitoring/readiness", summary="Evaluate workspace configuration readiness")
async def get_monitoring_readiness(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.MONITORING_READ))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    readiness = monitoring_service.evaluate_configuration_readiness(
        db, tenant=tenant, settings=settings
    )
    return {"success": True, "readiness": readiness.model_dump()}


# --- Business Onboarding ---


@router.get("/onboarding/status", summary="Get server-derived workspace onboarding status")
async def get_onboarding_status(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.ONBOARDING_READ))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    status_obj = monitoring_service.get_onboarding_status(db, tenant=tenant, settings=settings)
    return {"success": True, "onboarding": status_obj.model_dump()}


@router.put("/onboarding/steps/{step}", summary="Record current onboarding step progress")
async def put_onboarding_step(
    step: Annotated[str, Path()],
    payload: OnboardingStepUpdateRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.ONBOARDING_MANAGE))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    status_obj = monitoring_service.update_onboarding_step(
        db, tenant=tenant, step=step, next_step=payload.next_step, settings=settings
    )
    return {"success": True, "onboarding": status_obj.model_dump()}


@router.post("/onboarding/complete", summary="Idempotently complete business onboarding")
async def post_onboarding_complete(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.ONBOARDING_MANAGE))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    status_obj = monitoring_service.complete_onboarding(db, tenant=tenant, settings=settings)
    return {"success": True, "onboarding": status_obj.model_dump()}
