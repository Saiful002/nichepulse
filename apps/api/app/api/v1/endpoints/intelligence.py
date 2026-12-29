"""SignalIntel Milestone 05 Market Intelligence & Insights Engine REST API (M05.81-M05.92)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.permissions import require_header_permission
from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundException
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.intelligence import (
    IntelligenceRunCreateRequest,
    WorkflowStatusUpdateRequest,
)
from app.services import intelligence_service

router = APIRouter(prefix="/intelligence", tags=["Market Intelligence"])
DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


# --- Overview (M05.81) ---


@router.get("/overview", summary="Workspace market intelligence overview and data coverage")
async def get_intelligence_overview(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    overview = intelligence_service.get_intelligence_overview(db, tenant=tenant, settings=settings)
    return {"success": True, "overview": overview}


# --- Intelligence Runs (M05.82) ---


@router.post(
    "/runs",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Trigger a new AI-powered market intelligence analysis run",
)
async def create_intelligence_run(
    payload: IntelligenceRunCreateRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_REVIEW))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    run = intelligence_service.create_intelligence_run(
        db, tenant=tenant, payload=payload, settings=settings, enqueue=True
    )
    return {"success": True, "run": run.model_dump(mode="json")}


@router.get("/runs", summary="List workspace market intelligence analysis runs")
async def list_intelligence_runs(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
    settings: SettingsDep,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    capped = min(page_size, settings.max_page_size)
    runs, total = intelligence_service.list_runs(db, tenant=tenant, page=page, page_size=capped)
    return {
        "success": True,
        "runs": [r.model_dump(mode="json") for r in runs],
        "pagination": {"page": page, "page_size": capped, "total": total},
    }


@router.get("/runs/{run_id}", summary="Get live status and coverage details for a run")
async def get_intelligence_run(
    run_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    run = intelligence_service.get_run(db, tenant=tenant, run_id=run_id)
    return {"success": True, "run": run.model_dump(mode="json")}


@router.post("/runs/{run_id}/cancel", summary="Cancel a queued or running intelligence run")
async def cancel_intelligence_run(
    run_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_REVIEW))
    ],
) -> dict[str, object]:
    run = intelligence_service.cancel_run(db, tenant=tenant, run_id=run_id)
    return {"success": True, "run": run.model_dump(mode="json")}


# --- Insights Feed & Detail (M05.83) ---


@router.get("/insights", summary="List workspace intelligence insights with filters & pagination")
async def list_intelligence_insights(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
    settings: SettingsDep,
    category: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    competitor_id: uuid.UUID | None = Query(default=None),
    evidence_support_level: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    capped = min(page_size, settings.max_page_size)
    items, total = intelligence_service.list_insights(
        db,
        tenant=tenant,
        category=category,
        priority=priority,
        competitor_id=competitor_id,
        evidence_support_level=evidence_support_level,
        page=page,
        page_size=capped,
    )
    return {
        "success": True,
        "insights": [i.model_dump(mode="json") for i in items],
        "pagination": {"page": page, "page_size": capped, "total": total},
    }


@router.get("/insights/{insight_id}", summary="Get full insight details and linked evidence")
async def get_intelligence_insight(
    insight_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    ins = intelligence_service.get_insight(db, tenant=tenant, insight_id=insight_id)
    return {"success": True, "insight": ins.model_dump(mode="json")}


# --- Market Trends (M05.84) ---


@router.get("/trends", summary="List detected market trends for the workspace")
async def list_market_trends(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    trends = intelligence_service.list_trends(db, tenant=tenant)
    return {"success": True, "trends": trends}


@router.get("/trends/{trend_id}", summary="Get details for a specific market trend")
async def get_market_trend(
    trend_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    trends = intelligence_service.list_trends(db, tenant=tenant)
    match = next((t for t in trends if t["id"] == str(trend_id)), None)
    if match is None:
        raise NotFoundException("Market trend not found.")
    return {"success": True, "trend": match}


# --- Pricing Intelligence (M05.85) ---


@router.get(
    "/pricing/overview", summary="Pricing intelligence insights across workspace competitors"
)
async def get_pricing_overview(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    items, total = intelligence_service.list_insights(
        db, tenant=tenant, category="pricing", page=1, page_size=50
    )
    return {
        "success": True,
        "insights": [i.model_dump(mode="json") for i in items],
        "total": total,
    }


@router.get(
    "/pricing/competitors/{competitor_id}",
    summary="Pricing intelligence insights for a specific competitor",
)
async def get_competitor_pricing_intelligence(
    competitor_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    items, total = intelligence_service.list_insights(
        db,
        tenant=tenant,
        category="pricing",
        competitor_id=competitor_id,
        page=1,
        page_size=50,
    )
    return {
        "success": True,
        "insights": [i.model_dump(mode="json") for i in items],
        "total": total,
    }


# --- Product Launches (M05.86) ---


@router.get("/product-launches", summary="Product launch intelligence insights")
async def list_product_launch_insights(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
    competitor_id: uuid.UUID | None = Query(default=None),
) -> dict[str, object]:
    items, total = intelligence_service.list_insights(
        db,
        tenant=tenant,
        category="product_launch",
        competitor_id=competitor_id,
        page=1,
        page_size=50,
    )
    return {
        "success": True,
        "insights": [i.model_dump(mode="json") for i in items],
        "total": total,
    }


# --- Sentiment & Complaints (M05.87) ---


@router.get("/sentiment", summary="Customer sentiment analysis summaries and insights")
async def list_sentiment_intelligence(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    analyses = intelligence_service.list_sentiment(db, tenant=tenant)
    items, total = intelligence_service.list_insights(
        db, tenant=tenant, category="customer_sentiment", page=1, page_size=25
    )
    return {
        "success": True,
        "sentiment_analyses": analyses,
        "insights": [i.model_dump(mode="json") for i in items],
        "total": total,
    }


@router.get("/complaints", summary="Customer complaint intelligence insights")
async def list_complaint_intelligence(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    analyses = intelligence_service.list_sentiment(db, tenant=tenant)
    items, total = intelligence_service.list_insights(
        db, tenant=tenant, category="customer_complaint", page=1, page_size=25
    )
    return {
        "success": True,
        "sentiment_analyses": analyses,
        "insights": [i.model_dump(mode="json") for i in items],
        "total": total,
    }


# --- Product Opportunities (M05.88) ---


@router.get("/opportunities", summary="List ranked product opportunities for the workspace")
async def list_product_opportunities(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    opportunities = intelligence_service.list_opportunities(db, tenant=tenant)
    return {"success": True, "opportunities": opportunities}


@router.get("/opportunities/{opportunity_id}", summary="Get details for a product opportunity")
async def get_product_opportunity(
    opportunity_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    opportunities = intelligence_service.list_opportunities(db, tenant=tenant)
    match = next((o for o in opportunities if o["id"] == str(opportunity_id)), None)
    if match is None:
        raise NotFoundException("Product opportunity not found.")
    return {"success": True, "opportunity": match}


@router.patch(
    "/opportunities/{opportunity_id}",
    summary="Update workflow status of a product opportunity (save/accept/dismiss/completed)",
)
async def update_product_opportunity_status(
    opportunity_id: Annotated[uuid.UUID, Path()],
    payload: WorkflowStatusUpdateRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_REVIEW))
    ],
) -> dict[str, object]:
    res = intelligence_service.update_opportunity_status(
        db, tenant=tenant, opportunity_id=opportunity_id, status_val=payload.status
    )
    return {"success": True, "opportunity": res}


# --- Advertising Intelligence (M05.89) ---


@router.get("/advertising", summary="Public advertising intelligence insights")
async def list_advertising_intelligence(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    items, total = intelligence_service.list_insights(
        db, tenant=tenant, category="advertising", page=1, page_size=25
    )
    return {
        "success": True,
        "insights": [i.model_dump(mode="json") for i in items],
        "total": total,
    }


# --- Supplier Intelligence (M05.90) ---


@router.get("/suppliers", summary="Supplier intelligence insights")
async def list_supplier_intelligence(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    items, total = intelligence_service.list_insights(
        db, tenant=tenant, category="supplier", page=1, page_size=25
    )
    return {
        "success": True,
        "insights": [i.model_dump(mode="json") for i in items],
        "total": total,
    }


@router.get("/suppliers/{supplier_id}", summary="Get details for a supplier intelligence insight")
async def get_supplier_intelligence(
    supplier_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    ins = intelligence_service.get_insight(db, tenant=tenant, insight_id=supplier_id)
    if ins.insight_category != "supplier":
        raise NotFoundException("Supplier insight not found.")
    return {"success": True, "insight": ins.model_dump(mode="json")}


# --- Strategic Recommendations (M05.91 - M05.92) ---


@router.get("/recommendations", summary="List strategic business recommendations")
async def list_strategic_recommendations(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    recs = intelligence_service.list_recommendations(db, tenant=tenant)
    return {"success": True, "recommendations": recs}


@router.get(
    "/recommendations/{recommendation_id}",
    summary="Get details for a strategic recommendation",
)
async def get_strategic_recommendation(
    recommendation_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_READ))
    ],
) -> dict[str, object]:
    recs = intelligence_service.list_recommendations(db, tenant=tenant)
    match = next((r for r in recs if r["id"] == str(recommendation_id)), None)
    if match is None:
        raise NotFoundException("Strategic recommendation not found.")
    return {"success": True, "recommendation": match}


@router.patch(
    "/recommendations/{recommendation_id}",
    summary="Update workflow status of a strategic recommendation",
)
async def update_strategic_recommendation_status(
    recommendation_id: Annotated[uuid.UUID, Path()],
    payload: WorkflowStatusUpdateRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.INTELLIGENCE_REVIEW))
    ],
) -> dict[str, object]:
    res = intelligence_service.update_recommendation_status(
        db, tenant=tenant, recommendation_id=recommendation_id, status_val=payload.status
    )
    return {"success": True, "recommendation": res}
