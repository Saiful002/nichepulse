"""SignalIntel Milestone 07 Platform-Admin Billing Control Center & Revenue Analytics API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext
from app.api.dependencies.permissions import require_platform_permission
from app.core.config import Settings, get_settings
from app.core.permissions import PlatformPermission
from app.db.session import get_db
from app.models.billing import Payment, Subscription
from app.schemas.billing import (
    AdminEntitlementOverrideRequest,
    AdminPlanCreateRequest,
    AdminPlanUpdateRequest,
    AdminPlanVersionCreateRequest,
)
from app.services import revenue_analytics_service

router = APIRouter(prefix="/admin/billing", tags=["Admin Billing"])
DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("/overview", summary="Admin: SaaS revenue overview, subscriptions & collections")
async def admin_billing_overview(
    db: DbDep,
    _: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.BILLING_VIEW))
    ],
) -> dict[str, object]:
    analytics = revenue_analytics_service.calculate_revenue_analytics(db)
    return {"success": True, "overview": analytics}


@router.get("/analytics/revenue", summary="Admin: MRR, ARR, ARPA & revenue movement analytics")
async def admin_revenue_analytics(
    db: DbDep,
    _: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.BILLING_VIEW))
    ],
) -> dict[str, object]:
    return {"success": True, "analytics": revenue_analytics_service.calculate_revenue_analytics(db)}


@router.get(
    "/analytics/subscriptions", summary="Admin: Subscription distribution and trial conversion"
)
async def admin_subscription_analytics(
    db: DbDep,
    _: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.BILLING_VIEW))
    ],
) -> dict[str, object]:
    data = revenue_analytics_service.calculate_revenue_analytics(db)
    return {
        "success": True,
        "subscriptions_by_status": data["subscriptions_by_status"],
        "subscriptions_by_plan": data["subscriptions_by_plan"],
        "trial_analytics": data["trial_analytics"],
    }


@router.get("/analytics/churn", summary="Admin: Customer churn analytics")
async def admin_churn_analytics(
    db: DbDep,
    _: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.BILLING_VIEW))
    ],
) -> dict[str, object]:
    data = revenue_analytics_service.calculate_revenue_analytics(db)
    return {
        "success": True,
        "customer_churn_rate_pct": data["customer_churn_rate_pct"],
        "churned_mrr_minor": data["revenue_movement_minor"]["churned_mrr"],
    }


@router.get("/subscriptions", summary="Admin: List subscriptions")
async def admin_list_subscriptions(
    db: DbDep,
    _: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.BILLING_VIEW))
    ],
) -> dict[str, object]:
    rows = (
        db.execute(select(Subscription).order_by(Subscription.created_at.desc()).limit(100))
        .scalars()
        .all()
    )
    return {
        "success": True,
        "subscriptions": [
            {
                "id": str(s.id),
                "organization_id": str(s.organization_id),
                "provider": s.provider,
                "normalized_status": s.normalized_status,
                "current_period_end": (
                    s.current_period_end.isoformat() if s.current_period_end else None
                ),
                "created_at": s.created_at.isoformat(),
            }
            for s in rows
        ],
    }


@router.get("/plans", summary="Admin: List all plans including draft and archived")
async def admin_list_plans(
    db: DbDep,
    _: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.PLANS_MANAGE))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    return {
        "success": True,
        "plans": revenue_analytics_service.admin_list_all_plans(db, settings=settings),
    }


@router.post(
    "/plans", status_code=status.HTTP_201_CREATED, summary="Admin: Create a draft/active plan"
)
async def admin_create_plan(
    payload: AdminPlanCreateRequest,
    db: DbDep,
    auth: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.PLANS_MANAGE))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    res = revenue_analytics_service.admin_create_plan(
        db, actor_user_id=auth.user.id, payload=payload, settings=settings
    )
    return {"success": True, "plan": res}


@router.patch("/plans/{plan_id}", summary="Admin: Update plan metadata or status")
async def admin_update_plan(
    plan_id: Annotated[uuid.UUID, Path()],
    payload: AdminPlanUpdateRequest,
    db: DbDep,
    _: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.PLANS_MANAGE))
    ],
) -> dict[str, object]:
    res = revenue_analytics_service.admin_update_plan(db, plan_id=plan_id, payload=payload)
    return {"success": True, "plan": res}


@router.post(
    "/plans/{plan_id}/versions",
    status_code=status.HTTP_201_CREATED,
    summary="Admin: Publish a new versioned plan entitlement & price configuration",
)
async def admin_create_plan_version(
    plan_id: Annotated[uuid.UUID, Path()],
    payload: AdminPlanVersionCreateRequest,
    db: DbDep,
    auth: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.PLANS_MANAGE))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    res = revenue_analytics_service.admin_create_plan_version(
        db, plan_id=plan_id, actor_user_id=auth.user.id, payload=payload, settings=settings
    )
    return {"success": True, "version": res}


@router.post(
    "/overrides",
    status_code=status.HTTP_201_CREATED,
    summary="Admin: Create an audited entitlement override for an organization",
)
async def admin_create_override(
    payload: AdminEntitlementOverrideRequest,
    db: DbDep,
    auth: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.BILLING_MANAGE))
    ],
    settings: SettingsDep,
) -> dict[str, object]:
    res = revenue_analytics_service.admin_create_override(
        db, actor_user_id=auth.user.id, payload=payload, settings=settings
    )
    return {"success": True, "override": res}


@router.get("/payments", summary="Admin: List payment records")
async def admin_list_payments(
    db: DbDep,
    _: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.FINANCE_MANAGE))
    ],
) -> dict[str, object]:
    rows = (
        db.execute(select(Payment).order_by(Payment.created_at.desc()).limit(100)).scalars().all()
    )
    return {
        "success": True,
        "payments": [
            {
                "id": str(p.id),
                "organization_id": str(p.organization_id),
                "amount_minor": p.amount_minor,
                "refunded_amount_minor": p.refunded_amount_minor,
                "currency": p.currency,
                "payment_status": p.payment_status,
                "dispute_status": p.dispute_status,
                "created_at": p.created_at.isoformat(),
            }
            for p in rows
        ],
    }


@router.get("/webhooks", summary="Admin: Inspect received payment webhook events")
async def admin_list_webhooks(
    db: DbDep,
    _: Annotated[
        AuthContext, Depends(require_platform_permission(PlatformPermission.BILLING_VIEW))
    ],
) -> dict[str, object]:
    return {"success": True, "webhooks": revenue_analytics_service.admin_list_webhooks(db)}
