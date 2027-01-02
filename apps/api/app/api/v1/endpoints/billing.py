"""SignalIntel Milestone 07 Customer Billing, Checkout, Entitlements, Usage & Webhooks API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies.permissions import require_header_permission
from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundException
from app.core.permissions import Permission
from app.db.session import get_db
from app.models.billing import UsageEvent
from app.schemas.billing import (
    CancelSubscriptionRequest,
    CheckoutCreateRequest,
    PlanChangeRequest,
    TrialStartRequest,
)
from app.services import billing_service, entitlement_service, usage_service

router = APIRouter(prefix="/billing", tags=["Billing & Subscriptions"])
DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


# --- Public Plan Catalog (M07.127) ---


@router.get("/plans", summary="List published SignalIntel subscription plans and pricing")
async def list_public_plans(db: DbDep, settings: SettingsDep) -> dict[str, object]:
    plans = billing_service.list_public_plans(db, settings=settings)
    return {"success": True, "plans": plans, "billing_mode": settings.billing_mode}


@router.get("/plans/{plan_code}", summary="Get details for a published subscription plan")
async def get_public_plan(
    plan_code: Annotated[str, Path(min_length=2, max_length=48)],
    db: DbDep,
    settings: SettingsDep,
) -> dict[str, object]:
    plan = billing_service.get_public_plan(db, plan_code=plan_code, settings=settings)
    return {"success": True, "plan": plan}


# --- Subscription Lifecycle (M07.128, M07.130) ---


@router.get("/subscription", summary="Get current workspace subscription and resolved entitlements")
async def get_current_subscription(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_READ))],
    settings: SettingsDep,
) -> dict[str, object]:
    data = billing_service.get_current_subscription(db, tenant=tenant, settings=settings)
    return {"success": True, **data}


@router.get("/subscription/history", summary="Get subscription lifecycle event history")
async def get_subscription_history(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_READ))],
) -> dict[str, object]:
    history = billing_service.get_subscription_history(db, tenant=tenant)
    return {"success": True, "history": history}


@router.post("/subscription/change-preview", summary="Preview upgrade/downgrade impact and limits")
async def preview_plan_change(
    payload: PlanChangeRequest,
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_MANAGE))],
    settings: SettingsDep,
) -> dict[str, object]:
    preview = billing_service.preview_plan_change(
        db, tenant=tenant, payload=payload, settings=settings
    )
    return {"success": True, "preview": preview}


@router.post(
    "/subscription/change-plan", summary="Apply confirmed plan upgrade or schedule downgrade"
)
async def change_plan(
    payload: PlanChangeRequest,
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_MANAGE))],
    settings: SettingsDep,
) -> dict[str, object]:
    res = billing_service.change_plan(db, tenant=tenant, payload=payload, settings=settings)
    return {"success": True, "result": res}


@router.post("/subscription/cancel", summary="Cancel subscription at period end or immediately")
async def cancel_subscription(
    payload: CancelSubscriptionRequest,
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_MANAGE))],
    settings: SettingsDep,
) -> dict[str, object]:
    res = billing_service.cancel_subscription(db, tenant=tenant, payload=payload, settings=settings)
    return {"success": True, "subscription": res}


@router.post(
    "/subscription/reactivate", summary="Reactivate a subscription scheduled for cancellation"
)
async def reactivate_subscription(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_MANAGE))],
    settings: SettingsDep,
) -> dict[str, object]:
    res = billing_service.reactivate_subscription(db, tenant=tenant, settings=settings)
    return {"success": True, "subscription": res}


# --- Hosted Checkout (M07.129) ---


@router.post(
    "/checkout",
    status_code=status.HTTP_201_CREATED,
    summary="Create a secure hosted checkout session (authoritative backend pricing)",
)
async def create_checkout_session(
    payload: CheckoutCreateRequest,
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_MANAGE))],
    settings: SettingsDep,
) -> dict[str, object]:
    session = billing_service.create_checkout_session(
        db, tenant=tenant, payload=payload, settings=settings
    )
    return {"success": True, "checkout": session}


@router.get("/checkout/{checkout_id}", summary="Inspect checkout session status")
async def get_checkout_session(
    checkout_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_READ))],
) -> dict[str, object]:
    session = billing_service.get_checkout_session(db, tenant=tenant, checkout_id=checkout_id)
    return {"success": True, "checkout": session}


# --- Entitlements (M07.131) ---


@router.get("/entitlements", summary="Get normalized feature entitlements and numeric limits")
async def get_entitlements(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_READ))],
    settings: SettingsDep,
) -> dict[str, object]:
    ent = entitlement_service.resolve_entitlements(
        db, organization_id=tenant.organization_id, settings=settings
    )
    return {"success": True, "entitlements": ent.to_dict()}


@router.get("/entitlements/{feature_key}", summary="Check access for a single feature key")
async def check_feature_entitlement(
    feature_key: Annotated[str, Path(min_length=2, max_length=80)],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_READ))],
    settings: SettingsDep,
) -> dict[str, object]:
    ent = entitlement_service.resolve_entitlements(
        db, organization_id=tenant.organization_id, settings=settings
    )
    return {
        "success": True,
        "feature": feature_key,
        "enabled": ent.has_feature(feature_key),
        "plan_code": ent.plan_code,
    }


# --- Usage Dashboard & Ledger (M07.132) ---


@router.get("/usage", summary="Get live resource usage and periodic quota consumption")
async def get_usage_summary(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_READ))],
    settings: SettingsDep,
) -> dict[str, object]:
    summary = usage_service.get_usage_dashboard_summary(
        db, organization_id=tenant.organization_id, settings=settings
    )
    return {"success": True, "usage": summary}


@router.get("/usage/history", summary="List recent immutable metered usage events")
async def get_usage_history(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_READ))],
) -> dict[str, object]:
    rows = (
        db.execute(
            select(UsageEvent)
            .where(UsageEvent.organization_id == tenant.organization_id)
            .order_by(UsageEvent.created_at.desc())
            .limit(50)
        )
        .scalars()
        .all()
    )
    return {
        "success": True,
        "events": [
            {
                "id": str(e.id),
                "metric": e.metric,
                "quantity": e.quantity,
                "resource_type": e.resource_type,
                "resource_id": e.resource_id,
                "created_at": e.created_at.isoformat(),
            }
            for e in rows
        ],
    }


@router.get("/usage/{metric}", summary="Get usage detail for a specific metric")
async def get_metric_usage(
    metric: Annotated[str, Path(min_length=2, max_length=64)],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_READ))],
    settings: SettingsDep,
) -> dict[str, object]:
    summary = usage_service.get_usage_dashboard_summary(
        db, organization_id=tenant.organization_id, settings=settings
    )
    val = summary["resources"].get(metric) or summary["periodic_quotas"].get(metric)
    if val is None:
        raise NotFoundException(f"Usage metric '{metric}' not found.")
    return {"success": True, "metric": metric, "usage": val}


# --- Invoices, Payments & Portal (M07.133 - M07.134) ---


@router.get("/invoices", summary="List synchronized provider invoices for the workspace")
async def list_invoices(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_READ))],
) -> dict[str, object]:
    return {"success": True, "invoices": billing_service.list_invoices(db, tenant=tenant)}


@router.get("/invoices/{invoice_id}", summary="Get a single invoice record")
async def get_invoice(
    invoice_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_READ))],
) -> dict[str, object]:
    invs = billing_service.list_invoices(db, tenant=tenant)
    match = next((i for i in invs if i["id"] == str(invoice_id)), None)
    if match is None:
        raise NotFoundException("Invoice not found.")
    return {"success": True, "invoice": match}


@router.get("/payments", summary="List payment history for the workspace")
async def list_payments(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_READ))],
) -> dict[str, object]:
    return {"success": True, "payments": billing_service.list_payments(db, tenant=tenant)}


@router.post("/portal", summary="Create a hosted customer billing portal session")
async def create_portal_session(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_MANAGE))],
    settings: SettingsDep,
) -> dict[str, object]:
    portal = billing_service.create_portal_session(db, tenant=tenant, settings=settings)
    return {"success": True, "portal": portal}


# --- Free Trials (M07.135) ---


@router.get("/trial", summary="Get trial policy and eligibility status")
async def get_trial_status(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_READ))],
    settings: SettingsDep,
) -> dict[str, object]:
    sub_info = billing_service.get_current_subscription(db, tenant=tenant, settings=settings)
    return {
        "success": True,
        "trial_enabled": settings.billing_trial_enabled,
        "trial_days": settings.billing_trial_days,
        "eligible": settings.billing_trial_enabled and not sub_info["has_subscription"],
        "is_trial": sub_info["entitlements"]["is_trial"],
    }


@router.post(
    "/trial/start", status_code=status.HTTP_201_CREATED, summary="Start an eligible free trial"
)
async def start_trial(
    payload: TrialStartRequest,
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.BILLING_MANAGE))],
    settings: SettingsDep,
) -> dict[str, object]:
    res = billing_service.start_trial(db, tenant=tenant, payload=payload, settings=settings)
    return {"success": True, "trial": res}


# --- Verified Payment Provider Webhooks (M07.136) ---


@router.post("/webhooks/{provider}", summary="Receive and verify signed payment provider webhooks")
async def receive_billing_webhook(
    provider: Annotated[str, Path(min_length=2, max_length=32)],
    request: Request,
    db: DbDep,
    settings: SettingsDep,
) -> dict[str, object]:
    raw_body = await request.body()
    sig = (
        request.headers.get("paddle-signature")
        or request.headers.get("stripe-signature")
        or request.headers.get("x-mock-signature")
    )
    result = billing_service.ingest_and_process_webhook(
        db,
        provider_name=provider,
        raw_body=raw_body,
        signature_header=sig,
        settings=settings,
    )
    return {"success": True, "webhook": result}
