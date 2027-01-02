"""Deterministic SaaS Revenue Analytics & Admin Billing Control Center Service (M07.108-122)."""

from __future__ import annotations

import uuid
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ConflictException, NotFoundException
from app.models.billing import (
    EntitlementOverride,
    Payment,
    Plan,
    PlanPrice,
    PlanVersion,
    Subscription,
    SubscriptionHistory,
    WebhookEvent,
)
from app.schemas.billing import (
    AdminEntitlementOverrideRequest,
    AdminPlanCreateRequest,
    AdminPlanUpdateRequest,
    AdminPlanVersionCreateRequest,
)
from app.services.entitlement_service import invalidate_entitlement_cache, seed_default_plans


def calculate_revenue_analytics(db: Session) -> dict[str, Any]:
    """Compute MRR, ARR, ARPA, churn, trial conversion & cash collections in integer minor units."""
    subs = list(db.execute(select(Subscription)).scalars().all())
    prices = {p.id: p for p in db.execute(select(PlanPrice)).scalars().all()}
    plans = {p.id: p for p in db.execute(select(Plan)).scalars().all()}

    mrr_minor = 0
    paying_accounts = 0
    status_counts: Counter[str] = Counter()
    plan_dist: Counter[str] = Counter()
    trials_started = 0
    trials_converted = 0

    for s in subs:
        status_counts[s.normalized_status] += 1
        plan = plans.get(s.plan_id)
        if plan:
            plan_dist[plan.code] += 1
        if s.trial_start is not None:
            trials_started += 1
            if s.normalized_status == "active":
                trials_converted += 1

        if (
            s.normalized_status in ("active", "cancellation_scheduled")
            and s.plan_price_id in prices
        ):
            pr = prices[s.plan_price_id]
            monthly_equiv = (
                pr.amount_minor // 12 if pr.billing_interval == "annual" else pr.amount_minor
            )
            mrr_minor += monthly_equiv
            paying_accounts += 1

    arr_minor = mrr_minor * 12
    arpa_minor = (mrr_minor // paying_accounts) if paying_accounts > 0 else 0

    cancelled_count = status_counts.get("cancelled", 0) + status_counts.get("expired", 0)
    churn_denom = paying_accounts + cancelled_count
    churn_rate_pct = round((cancelled_count / churn_denom) * 100.0, 2) if churn_denom > 0 else 0.0
    trial_conv_pct = (
        round((trials_converted / trials_started) * 100.0, 2) if trials_started > 0 else 0.0
    )

    # Cash collection analytics (separate from MRR)
    payments = list(db.execute(select(Payment)).scalars().all())
    gross_collected = sum(
        p.amount_minor
        for p in payments
        if p.payment_status in ("succeeded", "partially_refunded", "refunded")
    )
    total_refunds = sum(p.refunded_amount_minor for p in payments)
    failed_payments = sum(1 for p in payments if p.payment_status == "failed")
    open_disputes = sum(1 for p in payments if p.dispute_status == "open")

    # Revenue movement from subscription_history
    hist_rows = list(db.execute(select(SubscriptionHistory)).scalars().all())
    new_mrr = sum(h.mrr_delta_minor for h in hist_rows if h.event_type == "subscription_activated")
    expansion_mrr = sum(
        h.mrr_delta_minor
        for h in hist_rows
        if h.event_type == "subscription_upgraded" and h.mrr_delta_minor > 0
    )
    churned_mrr = sum(
        abs(h.mrr_delta_minor)
        for h in hist_rows
        if h.event_type == "subscription_cancelled" and h.mrr_delta_minor < 0
    )

    return {
        "currency": "USD",
        "mrr_minor": mrr_minor,
        "arr_minor": arr_minor,
        "arr_label": "Annualized Recurring Revenue (MRR x 12, not guaranteed future revenue)",
        "arpa_minor": arpa_minor,
        "paying_accounts": paying_accounts,
        "subscriptions_by_status": dict(status_counts),
        "subscriptions_by_plan": dict(plan_dist),
        "customer_churn_rate_pct": churn_rate_pct,
        "trial_analytics": {
            "trials_started": trials_started,
            "trials_converted": trials_converted,
            "conversion_rate_pct": trial_conv_pct,
        },
        "revenue_movement_minor": {
            "new_mrr": new_mrr,
            "expansion_mrr": expansion_mrr,
            "churned_mrr": churned_mrr,
        },
        "cash_collection_minor": {
            "gross_collected": gross_collected,
            "refunds": total_refunds,
            "net_collected": max(0, gross_collected - total_refunds),
            "failed_payment_count": failed_payments,
            "open_disputes": open_disputes,
        },
    }


def admin_create_plan(
    db: Session, *, actor_user_id: uuid.UUID, payload: AdminPlanCreateRequest, settings: Settings
) -> dict[str, Any]:
    code = payload.code.strip().lower()
    if db.execute(select(Plan).where(Plan.code == code)).scalar_one_or_none() is not None:
        raise ConflictException(f"Plan code '{code}' already exists.")
    now = datetime.now(UTC)
    plan = Plan(
        code=code,
        name=payload.name.strip(),
        description=payload.description.strip(),
        status=payload.status,
        display_order=payload.display_order,
        created_at=now,
        updated_at=now,
    )
    db.add(plan)
    db.flush()
    ver = PlanVersion(
        plan_id=plan.id,
        version_number=1,
        entitlement_configuration_json=payload.entitlement_configuration,
        effective_from=now,
        created_by_user_id=actor_user_id,
        created_at=now,
    )
    db.add(ver)
    db.flush()
    db.add(
        PlanPrice(
            plan_version_id=ver.id,
            currency=payload.currency.upper(),
            amount_minor=payload.amount_minor,
            billing_interval="monthly",
            provider=settings.billing_provider,
            provider_product_id=f"prod_{settings.billing_provider}_{code}",
            provider_price_id=f"price_{settings.billing_provider}_{code}_v1",
            environment=settings.billing_mode,
            is_active=True,
            created_at=now,
        )
    )
    db.commit()
    return {"id": str(plan.id), "code": plan.code, "name": plan.name, "status": plan.status}


def admin_update_plan(
    db: Session, *, plan_id: uuid.UUID, payload: AdminPlanUpdateRequest
) -> dict[str, Any]:
    plan = db.execute(select(Plan).where(Plan.id == plan_id)).scalar_one_or_none()
    if plan is None:
        raise NotFoundException("Plan not found.")
    if payload.name is not None:
        plan.name = payload.name.strip()
    if payload.description is not None:
        plan.description = payload.description.strip()
    if payload.status is not None:
        plan.status = payload.status
    if payload.display_order is not None:
        plan.display_order = payload.display_order
    plan.updated_at = datetime.now(UTC)
    db.commit()
    return {"id": str(plan.id), "code": plan.code, "name": plan.name, "status": plan.status}


def admin_create_plan_version(
    db: Session,
    *,
    plan_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    payload: AdminPlanVersionCreateRequest,
    settings: Settings,
) -> dict[str, Any]:
    plan = db.execute(select(Plan).where(Plan.id == plan_id)).scalar_one_or_none()
    if plan is None:
        raise NotFoundException("Plan not found.")
    max_v = int(
        db.execute(
            select(func.coalesce(func.max(PlanVersion.version_number), 0)).where(
                PlanVersion.plan_id == plan.id
            )
        ).scalar_one()
        or 0
    )
    now = datetime.now(UTC)
    ver = PlanVersion(
        plan_id=plan.id,
        version_number=max_v + 1,
        entitlement_configuration_json=payload.entitlement_configuration,
        effective_from=now,
        created_by_user_id=actor_user_id,
        created_at=now,
    )
    db.add(ver)
    db.flush()
    db.add(
        PlanPrice(
            plan_version_id=ver.id,
            currency=payload.currency.upper(),
            amount_minor=payload.amount_minor,
            billing_interval=payload.billing_interval,
            provider=settings.billing_provider,
            provider_product_id=payload.provider_product_id
            or f"prod_{settings.billing_provider}_{plan.code}",
            provider_price_id=payload.provider_price_id
            or f"price_{settings.billing_provider}_{plan.code}_v{ver.version_number}",
            environment=settings.billing_mode,
            is_active=True,
            created_at=now,
        )
    )
    db.commit()
    return {
        "plan_id": str(plan.id),
        "version_id": str(ver.id),
        "version_number": ver.version_number,
    }


def admin_create_override(
    db: Session,
    *,
    actor_user_id: uuid.UUID,
    payload: AdminEntitlementOverrideRequest,
    settings: Settings,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    ov = EntitlementOverride(
        organization_id=payload.organization_id,
        feature_key=payload.feature_key.strip(),
        override_value_json=payload.override_value,
        reason=payload.reason.strip(),
        effective_from=now,
        expires_at=payload.expires_at,
        created_by_user_id=actor_user_id,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    db.add(ov)
    db.commit()
    invalidate_entitlement_cache(settings, payload.organization_id)
    return {
        "id": str(ov.id),
        "organization_id": str(ov.organization_id),
        "feature_key": ov.feature_key,
    }


def admin_list_webhooks(db: Session) -> list[dict[str, Any]]:
    rows = (
        db.execute(select(WebhookEvent).order_by(WebhookEvent.received_at.desc()).limit(50))
        .scalars()
        .all()
    )
    return [
        {
            "id": str(w.id),
            "provider": w.provider,
            "provider_event_id": w.provider_event_id,
            "event_type": w.event_type,
            "environment": w.environment,
            "processing_status": w.processing_status,
            "attempt_count": w.attempt_count,
            "last_error": w.last_error,
            "received_at": w.received_at.isoformat(),
        }
        for w in rows
    ]


def admin_list_all_plans(db: Session, *, settings: Settings) -> list[dict[str, Any]]:
    seed_default_plans(db, settings)
    from app.services.billing_service import _serialize_plan

    rows = db.execute(select(Plan).order_by(Plan.display_order.asc())).scalars().all()
    return [_serialize_plan(db, p) for p in rows]
