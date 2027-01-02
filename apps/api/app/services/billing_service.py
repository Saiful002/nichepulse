"""Milestone 07 Checkout, Webhook Engine, Subscription Lifecycle, Trials, Portal & Invoices."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.db.tenant_context import set_tenant_context
from app.models.billing import (
    BillingCustomer,
    CheckoutSession,
    Invoice,
    Payment,
    Plan,
    PlanPrice,
    PlanVersion,
    Subscription,
    SubscriptionHistory,
    WebhookEvent,
)
from app.models.competitor import Competitor
from app.models.organization import Organization
from app.schemas.billing import (
    CancelSubscriptionRequest,
    CheckoutCreateRequest,
    PlanChangeRequest,
    TrialStartRequest,
)
from app.services.audit_service import record_audit_event
from app.services.email_service import get_email_service
from app.services.entitlement_service import (
    invalidate_entitlement_cache,
    resolve_entitlements,
    seed_default_plans,
)
from app.services.payment_providers import NormalizedWebhookEvent, get_payment_provider

logger = logging.getLogger(__name__)


def _latest_plan_version_and_price(
    db: Session,
    *,
    plan: Plan,
    billing_interval: str,
    settings: Settings,
) -> tuple[PlanVersion, PlanPrice]:
    ver = (
        db.execute(
            select(PlanVersion)
            .where(PlanVersion.plan_id == plan.id)
            .order_by(PlanVersion.version_number.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    if ver is None:
        raise BadRequestException(f"Plan '{plan.code}' has no published version.")

    price = (
        db.execute(
            select(PlanPrice)
            .where(
                PlanPrice.plan_version_id == ver.id,
                PlanPrice.billing_interval == billing_interval,
                PlanPrice.provider == settings.billing_provider,
                PlanPrice.environment == settings.billing_mode,
                PlanPrice.is_active.is_(True),
            )
            .order_by(PlanPrice.created_at.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    if price is None:
        price = (
            db.execute(
                select(PlanPrice)
                .where(
                    PlanPrice.plan_version_id == ver.id,
                    PlanPrice.billing_interval == billing_interval,
                    PlanPrice.is_active.is_(True),
                )
                .order_by(PlanPrice.created_at.desc())
                .limit(1)
            )
            .scalars()
            .first()
        )
    if price is None:
        raise BadRequestException(
            f"Plan '{plan.code}' does not have an active '{billing_interval}' price."
        )
    return ver, price


def _serialize_plan(db: Session, plan: Plan) -> dict[str, Any]:
    ver = (
        db.execute(
            select(PlanVersion)
            .where(PlanVersion.plan_id == plan.id)
            .order_by(PlanVersion.version_number.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    prices = []
    if ver:
        p_rows = (
            db.execute(
                select(PlanPrice).where(
                    PlanPrice.plan_version_id == ver.id, PlanPrice.is_active.is_(True)
                )
            )
            .scalars()
            .all()
        )
        prices = [
            {
                "id": str(pr.id),
                "currency": pr.currency,
                "amount_minor": pr.amount_minor,
                "amount_major": pr.amount_minor / 100.0,
                "billing_interval": pr.billing_interval,
                "environment": pr.environment,
            }
            for pr in p_rows
        ]
    cfg = (ver.entitlement_configuration_json if ver else {}) or {}
    return {
        "id": str(plan.id),
        "code": plan.code,
        "name": plan.name,
        "description": plan.description,
        "status": plan.status,
        "display_order": plan.display_order,
        "version_number": ver.version_number if ver else 1,
        "prices": prices,
        "limits": cfg.get("limits", {}),
        "features": cfg.get("features", {}),
    }


def list_public_plans(db: Session, *, settings: Settings) -> list[dict[str, Any]]:
    seed_default_plans(db, settings)
    rows = (
        db.execute(select(Plan).where(Plan.status == "active").order_by(Plan.display_order.asc()))
        .scalars()
        .all()
    )
    return [_serialize_plan(db, p) for p in rows]


def get_public_plan(db: Session, *, plan_code: str, settings: Settings) -> dict[str, Any]:
    seed_default_plans(db, settings)
    plan = db.execute(
        select(Plan).where(Plan.code == plan_code.strip().lower(), Plan.status == "active")
    ).scalar_one_or_none()
    if plan is None:
        raise NotFoundException("Subscription plan not found.")
    return _serialize_plan(db, plan)


def _get_or_create_billing_customer(
    db: Session, *, tenant: TenantContext, settings: Settings
) -> BillingCustomer:
    provider = get_payment_provider(settings)
    cust = db.execute(
        select(BillingCustomer).where(
            BillingCustomer.organization_id == tenant.organization_id,
            BillingCustomer.provider == provider.provider_name,
            BillingCustomer.environment == settings.billing_mode,
        )
    ).scalar_one_or_none()
    if cust is not None:
        return cust

    org = db.execute(
        select(Organization).where(Organization.id == tenant.organization_id)
    ).scalar_one_or_none()
    res = provider.create_customer(
        organization_id=tenant.organization_id,
        email=tenant.user.email,
        name=org.name if org else tenant.user.full_name,
    )
    now = datetime.now(UTC)
    cust = BillingCustomer(
        organization_id=tenant.organization_id,
        provider=provider.provider_name,
        provider_customer_id=res.provider_customer_id,
        billing_email=tenant.user.email,
        billing_name=org.name if org else tenant.user.full_name,
        environment=settings.billing_mode,
        created_at=now,
        updated_at=now,
    )
    db.add(cust)
    db.flush()
    return cust


# --- Checkout (M07.46 - M07.49) ---


def create_checkout_session(
    db: Session,
    *,
    tenant: TenantContext,
    payload: CheckoutCreateRequest,
    settings: Settings,
) -> dict[str, Any]:
    seed_default_plans(db, settings)
    if payload.billing_interval == "annual" and not settings.billing_annual_plans_enabled:
        raise BadRequestException("Annual billing is not currently enabled.")

    plan = db.execute(
        select(Plan).where(Plan.code == payload.plan_code.strip().lower(), Plan.status == "active")
    ).scalar_one_or_none()
    if plan is None:
        raise NotFoundException("Selected subscription plan is not available.")

    ver, price = _latest_plan_version_and_price(
        db, plan=plan, billing_interval=payload.billing_interval, settings=settings
    )
    if price.environment != settings.billing_mode:
        raise BadRequestException("Price environment mismatch.")

    # Prevent duplicate active paid subscription checkout
    active_sub = (
        db.execute(
            select(Subscription).where(
                Subscription.organization_id == tenant.organization_id,
                Subscription.normalized_status.in_(("active", "cancellation_scheduled")),
            )
        )
        .scalars()
        .first()
    )
    if active_sub is not None:
        raise ConflictException(
            "Organization already has an active subscription. Use /subscription/change-plan instead."
        )

    cust = _get_or_create_billing_customer(db, tenant=tenant, settings=settings)
    provider = get_payment_provider(settings)
    idem_key = f"chk:{tenant.organization_id}:{plan.code}:{payload.billing_interval}:{uuid.uuid4().hex[:8]}"
    prov_res = provider.create_checkout_session(
        organization_id=tenant.organization_id,
        provider_customer_id=cust.provider_customer_id,
        provider_price_id=price.provider_price_id,
        plan_code=plan.code,
        success_url=settings.billing_success_url,
        cancel_url=settings.billing_cancel_url,
        idempotency_key=idem_key,
    )

    now = datetime.now(UTC)
    sess = CheckoutSession(
        organization_id=tenant.organization_id,
        billing_customer_id=cust.id,
        plan_id=plan.id,
        plan_version_id=ver.id,
        plan_price_id=price.id,
        provider=provider.provider_name,
        provider_session_id=prov_res.provider_session_id,
        checkout_url=prov_res.checkout_url,
        status="open",
        idempotency_key=idem_key,
        created_by_user_id=tenant.user.id,
        expires_at=prov_res.expires_at,
        created_at=now,
        updated_at=now,
    )
    db.add(sess)
    db.flush()

    record_audit_event(
        db,
        action="billing.checkout_created",
        resource_type="checkout_session",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=sess.id,
        metadata={
            "plan_code": plan.code,
            "amount_minor": price.amount_minor,
            "provider": provider.provider_name,
        },
    )
    db.commit()

    return {
        "checkout_id": str(sess.id),
        "provider": sess.provider,
        "provider_session_id": sess.provider_session_id,
        "checkout_url": sess.checkout_url,
        "plan_code": plan.code,
        "amount_minor": price.amount_minor,
        "currency": price.currency,
        "status": sess.status,
        "expires_at": sess.expires_at.isoformat() if sess.expires_at else None,
    }


def get_checkout_session(
    db: Session, *, tenant: TenantContext, checkout_id: uuid.UUID
) -> dict[str, Any]:
    sess = db.execute(
        select(CheckoutSession).where(
            CheckoutSession.id == checkout_id,
            CheckoutSession.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if sess is None:
        raise NotFoundException("Checkout session not found.")
    return {
        "checkout_id": str(sess.id),
        "provider": sess.provider,
        "provider_session_id": sess.provider_session_id,
        "checkout_url": sess.checkout_url,
        "status": sess.status,
        "completed_at": sess.completed_at.isoformat() if sess.completed_at else None,
    }


# --- Webhook Processing (M07.50 - M07.56) ---


def _notify_billing_event(
    settings: Settings, *, to_email: str, subject: str, body_line: str
) -> None:
    try:
        svc = get_email_service(settings)
        svc.send(
            to_email=to_email,
            subject=f"{subject} — SignalIntel",
            text_body=f"{body_line}\n\nManage billing at {settings.billing_portal_return_url}",
            html_body=f"<p>{body_line}</p><p><a href='{settings.billing_portal_return_url}'>Manage Billing</a></p>",
        )
    except Exception as exc:
        logger.warning("Billing notification skipped (%s)", type(exc).__name__)


def _apply_normalized_webhook_event(
    db: Session, *, norm: NormalizedWebhookEvent, settings: Settings
) -> None:
    """Apply a verified, normalized provider event transactionally under tenant RLS."""
    if not norm.organization_id:
        raise ValueError("Webhook event missing organization_id.")
    org_id = uuid.UUID(norm.organization_id)
    set_tenant_context(db, organization_id=org_id, user_id=None)

    now = datetime.now(UTC)
    sub = (
        db.execute(
            select(Subscription)
            .where(Subscription.organization_id == org_id)
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    cust = (
        db.execute(
            select(BillingCustomer)
            .where(BillingCustomer.organization_id == org_id)
            .order_by(BillingCustomer.created_at.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )

    if norm.normalized_type == "subscription_activated":
        seed_default_plans(db, settings)
        plan_code = (norm.plan_code or "basic").lower()
        plan = db.execute(select(Plan).where(Plan.code == plan_code)).scalar_one_or_none()
        if plan is None:
            raise ValueError(f"Unknown plan_code '{plan_code}' in webhook.")
        ver, price = _latest_plan_version_and_price(
            db, plan=plan, billing_interval="monthly", settings=settings
        )

        if norm.provider_session_id:
            chk = db.execute(
                select(CheckoutSession).where(
                    CheckoutSession.organization_id == org_id,
                    CheckoutSession.provider_session_id == norm.provider_session_id,
                )
            ).scalar_one_or_none()
            if chk:
                chk.status = "completed"
                chk.completed_at = now

        prev_status = sub.normalized_status if sub else None
        prev_plan_id = sub.plan_id if sub else None
        if sub is None:
            sub = Subscription(
                organization_id=org_id,
                billing_customer_id=cust.id if cust else None,
                plan_id=plan.id,
                plan_version_id=ver.id,
                plan_price_id=price.id,
                provider=norm.provider,
                provider_subscription_id=norm.provider_subscription_id
                or f"sub_{norm.provider}_{uuid.uuid4().hex[:12]}",
                provider_status="active",
                normalized_status="active",
                current_period_start=norm.period_start or now,
                current_period_end=norm.period_end or (now + timedelta(days=30)),
                activated_at=now,
                created_at=now,
                updated_at=now,
            )
            db.add(sub)
            db.flush()
        else:
            sub.plan_id = plan.id
            sub.plan_version_id = ver.id
            sub.plan_price_id = price.id
            sub.provider_subscription_id = (
                norm.provider_subscription_id or sub.provider_subscription_id
            )
            sub.provider_status = "active"
            sub.normalized_status = "active"
            sub.current_period_start = norm.period_start or now
            sub.current_period_end = norm.period_end or (now + timedelta(days=30))
            sub.cancel_at_period_end = False
            sub.grace_period_end = None
            sub.activated_at = sub.activated_at or now
            sub.updated_at = now

        db.add(
            SubscriptionHistory(
                organization_id=org_id,
                subscription_id=sub.id,
                event_type="subscription_activated",
                previous_status=prev_status,
                new_status="active",
                previous_plan_id=prev_plan_id,
                new_plan_id=plan.id,
                mrr_delta_minor=price.amount_minor,
                metadata_json={"provider_event_id": norm.provider_event_id},
                created_at=now,
            )
        )
        invalidate_entitlement_cache(settings, org_id)
        if cust:
            _notify_billing_event(
                settings,
                to_email=cust.billing_email,
                subject="Subscription Activated",
                body_line=f"Your SignalIntel {plan.name} subscription is now active.",
            )

    elif norm.normalized_type == "payment_succeeded":
        inv_id = None
        if norm.provider_invoice_id:
            inv = db.execute(
                select(Invoice).where(
                    Invoice.provider == norm.provider,
                    Invoice.provider_invoice_id == norm.provider_invoice_id,
                )
            ).scalar_one_or_none()
            if inv is None:
                inv = Invoice(
                    organization_id=org_id,
                    subscription_id=sub.id if sub else None,
                    provider=norm.provider,
                    provider_invoice_id=norm.provider_invoice_id,
                    invoice_number=norm.invoice_number
                    or f"INV-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
                    period_start=norm.period_start or now,
                    period_end=norm.period_end or (now + timedelta(days=30)),
                    subtotal_minor=norm.amount_minor,
                    total_minor=norm.amount_minor,
                    amount_paid_minor=norm.amount_minor,
                    currency=norm.currency,
                    status="paid",
                    invoice_url=norm.invoice_url,
                    pdf_url=norm.pdf_url,
                    created_at=now,
                    updated_at=now,
                )
                db.add(inv)
                db.flush()
            else:
                inv.status = "paid"
                inv.amount_paid_minor = norm.amount_minor
                inv.updated_at = now
            inv_id = inv.id

        pay_ref = norm.provider_payment_id or f"pay_{norm.provider_event_id}"
        existing_pay = db.execute(
            select(Payment).where(
                Payment.provider == norm.provider, Payment.provider_payment_id == pay_ref
            )
        ).scalar_one_or_none()
        if existing_pay is None:
            db.add(
                Payment(
                    organization_id=org_id,
                    subscription_id=sub.id if sub else None,
                    invoice_id=inv_id,
                    provider=norm.provider,
                    provider_payment_id=pay_ref,
                    amount_minor=norm.amount_minor,
                    currency=norm.currency,
                    payment_status="succeeded",
                    paid_at=now,
                    created_at=now,
                    updated_at=now,
                )
            )

        if sub is not None:
            prev_st = sub.normalized_status
            sub.normalized_status = "active"
            sub.provider_status = "active"
            sub.grace_period_end = None
            if norm.period_start and norm.period_end:
                sub.current_period_start = norm.period_start
                sub.current_period_end = norm.period_end
            sub.updated_at = now
            db.add(
                SubscriptionHistory(
                    organization_id=org_id,
                    subscription_id=sub.id,
                    event_type=(
                        "subscription_renewed" if prev_st == "active" else "payment_recovered"
                    ),
                    previous_status=prev_st,
                    new_status="active",
                    previous_plan_id=sub.plan_id,
                    new_plan_id=sub.plan_id,
                    mrr_delta_minor=0,
                    metadata_json={"provider_event_id": norm.provider_event_id},
                    created_at=now,
                )
            )
            invalidate_entitlement_cache(settings, org_id)

    elif norm.normalized_type == "payment_failed":
        pay_ref = norm.provider_payment_id or f"payfail_{norm.provider_event_id}"
        if (
            db.execute(
                select(Payment).where(
                    Payment.provider == norm.provider, Payment.provider_payment_id == pay_ref
                )
            ).scalar_one_or_none()
            is None
        ):
            db.add(
                Payment(
                    organization_id=org_id,
                    subscription_id=sub.id if sub else None,
                    provider=norm.provider,
                    provider_payment_id=pay_ref,
                    amount_minor=norm.amount_minor,
                    currency=norm.currency,
                    payment_status="failed",
                    failure_reason=norm.failure_reason or "Payment authorization failed.",
                    created_at=now,
                    updated_at=now,
                )
            )
        if sub is not None:
            prev_st = sub.normalized_status
            sub.normalized_status = "past_due"
            sub.provider_status = "past_due"
            sub.grace_period_end = now + timedelta(days=settings.billing_grace_period_days)
            sub.updated_at = now
            db.add(
                SubscriptionHistory(
                    organization_id=org_id,
                    subscription_id=sub.id,
                    event_type="payment_failed",
                    previous_status=prev_st,
                    new_status="past_due",
                    previous_plan_id=sub.plan_id,
                    new_plan_id=sub.plan_id,
                    mrr_delta_minor=0,
                    metadata_json={"grace_period_end": sub.grace_period_end.isoformat()},
                    created_at=now,
                )
            )
            invalidate_entitlement_cache(settings, org_id)
            if cust:
                _notify_billing_event(
                    settings,
                    to_email=cust.billing_email,
                    subject="Action Required: Payment Failed",
                    body_line=(
                        f"Your SignalIntel payment failed. Please update your payment method "
                        f"before {sub.grace_period_end.strftime('%Y-%m-%d')} to avoid service interruption."
                    ),
                )

    elif norm.normalized_type == "subscription_cancelled":
        if sub is not None:
            prev_st = sub.normalized_status
            price = (
                db.execute(
                    select(PlanPrice).where(PlanPrice.id == sub.plan_price_id)
                ).scalar_one_or_none()
                if sub.plan_price_id
                else None
            )
            sub.normalized_status = "cancelled"
            sub.provider_status = "canceled"
            sub.cancelled_at = now
            sub.updated_at = now
            db.add(
                SubscriptionHistory(
                    organization_id=org_id,
                    subscription_id=sub.id,
                    event_type="subscription_cancelled",
                    previous_status=prev_st,
                    new_status="cancelled",
                    previous_plan_id=sub.plan_id,
                    new_plan_id=sub.plan_id,
                    mrr_delta_minor=-(price.amount_minor if price else 0),
                    metadata_json={"provider_event_id": norm.provider_event_id},
                    created_at=now,
                )
            )
            invalidate_entitlement_cache(settings, org_id)

    elif norm.normalized_type == "refund_recorded" and norm.provider_payment_id:
        pay = db.execute(
            select(Payment).where(
                Payment.provider == norm.provider,
                Payment.provider_payment_id == norm.provider_payment_id,
            )
        ).scalar_one_or_none()
        if pay is not None:
            pay.refunded_amount_minor = min(
                pay.amount_minor, norm.refund_amount_minor or pay.amount_minor
            )
            pay.payment_status = (
                "refunded"
                if pay.refunded_amount_minor >= pay.amount_minor
                else "partially_refunded"
            )
            pay.updated_at = now

    elif norm.normalized_type == "dispute_opened" and norm.provider_payment_id:
        pay = db.execute(
            select(Payment).where(
                Payment.provider == norm.provider,
                Payment.provider_payment_id == norm.provider_payment_id,
            )
        ).scalar_one_or_none()
        if pay is not None:
            pay.dispute_status = norm.dispute_status or "open"
            pay.updated_at = now


def ingest_and_process_webhook(
    db: Session,
    *,
    provider_name: str,
    raw_body: bytes,
    signature_header: str | None,
    settings: Settings,
) -> dict[str, Any]:
    """Verify signature, persist idempotent WebhookEvent, and process cleanly (M07.50-56)."""
    provider = get_payment_provider(settings, provider_override=provider_name)
    try:
        norm = provider.verify_and_normalize_webhook(
            raw_body=raw_body, signature_header=signature_header
        )
    except Exception as exc:
        raise BadRequestException(f"Webhook signature verification failed: {exc}") from exc

    # Environment guard
    if norm.environment != settings.billing_mode:
        raise BadRequestException("Webhook environment does not match configured BILLING_MODE.")

    existing = db.execute(
        select(WebhookEvent).where(
            WebhookEvent.provider == norm.provider,
            WebhookEvent.provider_event_id == norm.provider_event_id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return {
            "event_id": str(existing.id),
            "provider_event_id": existing.provider_event_id,
            "status": "duplicate_ignored",
        }

    now = datetime.now(UTC)
    evt = WebhookEvent(
        provider=norm.provider,
        provider_event_id=norm.provider_event_id,
        event_type=norm.raw_event_type,
        environment=norm.environment,
        payload_json=norm.raw_payload,
        processing_status="received",
        attempt_count=1,
        received_at=now,
        created_at=now,
    )
    db.add(evt)
    db.flush()

    try:
        _apply_normalized_webhook_event(db, norm=norm, settings=settings)
        evt.processing_status = "processed"
        evt.processed_at = datetime.now(UTC)
        db.commit()
    except Exception as exc:
        logger.warning(
            "Webhook %s processing failed: %s", evt.provider_event_id, type(exc).__name__
        )
        evt.processing_status = "failed"
        evt.last_error = str(exc)[:450]
        db.commit()

    return {
        "event_id": str(evt.id),
        "provider_event_id": evt.provider_event_id,
        "status": evt.processing_status,
    }


# --- Subscription Lifecycle, Plan Changes & Trials (M07.57 - M07.73) ---


def get_current_subscription(
    db: Session, *, tenant: TenantContext, settings: Settings
) -> dict[str, Any]:
    sub = (
        db.execute(
            select(Subscription)
            .where(Subscription.organization_id == tenant.organization_id)
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    ent = resolve_entitlements(db, organization_id=tenant.organization_id, settings=settings)
    if sub is None:
        return {
            "has_subscription": False,
            "subscription": None,
            "entitlements": ent.to_dict(),
        }
    plan = db.execute(select(Plan).where(Plan.id == sub.plan_id)).scalar_one_or_none()
    price = (
        db.execute(select(PlanPrice).where(PlanPrice.id == sub.plan_price_id)).scalar_one_or_none()
        if sub.plan_price_id
        else None
    )
    return {
        "has_subscription": True,
        "subscription": {
            "id": str(sub.id),
            "plan_code": plan.code if plan else "unknown",
            "plan_name": plan.name if plan else "Subscription",
            "amount_minor": price.amount_minor if price else 0,
            "currency": price.currency if price else "USD",
            "billing_interval": price.billing_interval if price else "monthly",
            "provider": sub.provider,
            "provider_status": sub.provider_status,
            "normalized_status": sub.normalized_status,
            "current_period_start": (
                sub.current_period_start.isoformat() if sub.current_period_start else None
            ),
            "current_period_end": (
                sub.current_period_end.isoformat() if sub.current_period_end else None
            ),
            "trial_end": sub.trial_end.isoformat() if sub.trial_end else None,
            "cancel_at_period_end": sub.cancel_at_period_end,
            "cancellation_effective_at": (
                sub.cancellation_effective_at.isoformat() if sub.cancellation_effective_at else None
            ),
            "grace_period_end": sub.grace_period_end.isoformat() if sub.grace_period_end else None,
        },
        "entitlements": ent.to_dict(),
    }


def get_subscription_history(db: Session, *, tenant: TenantContext) -> list[dict[str, Any]]:
    rows = (
        db.execute(
            select(SubscriptionHistory)
            .where(SubscriptionHistory.organization_id == tenant.organization_id)
            .order_by(SubscriptionHistory.created_at.desc())
            .limit(50)
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(r.id),
            "event_type": r.event_type,
            "previous_status": r.previous_status,
            "new_status": r.new_status,
            "mrr_delta_minor": r.mrr_delta_minor,
            "metadata": r.metadata_json,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


def preview_plan_change(
    db: Session, *, tenant: TenantContext, payload: PlanChangeRequest, settings: Settings
) -> dict[str, Any]:
    seed_default_plans(db, settings)
    sub = (
        db.execute(
            select(Subscription)
            .where(Subscription.organization_id == tenant.organization_id)
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    if sub is None or sub.normalized_status not in ("active", "trialing", "cancellation_scheduled"):
        raise BadRequestException("No active subscription available to change.")

    curr_plan = db.execute(select(Plan).where(Plan.id == sub.plan_id)).scalar_one()
    curr_price = (
        db.execute(select(PlanPrice).where(PlanPrice.id == sub.plan_price_id)).scalar_one_or_none()
        if sub.plan_price_id
        else None
    )
    target_plan = db.execute(
        select(Plan).where(Plan.code == payload.target_plan_code.lower(), Plan.status == "active")
    ).scalar_one_or_none()
    if target_plan is None:
        raise NotFoundException("Target subscription plan not found.")
    target_ver, target_price = _latest_plan_version_and_price(
        db, plan=target_plan, billing_interval=payload.billing_interval, settings=settings
    )

    curr_amt = curr_price.amount_minor if curr_price else 0
    is_upgrade = target_price.amount_minor > curr_amt

    # Over-limit check for downgrades (M07.62)
    target_limits = (target_ver.entitlement_configuration_json or {}).get("limits", {})
    active_comps = int(
        db.execute(
            select(func.count(Competitor.id)).where(
                Competitor.organization_id == tenant.organization_id,
                Competitor.tracking_status != "archived",
            )
        ).scalar_one()
        or 0
    )
    new_comp_limit = int(target_limits.get("competitors_per_workspace", 10))
    over_limit_resources = []
    if active_comps > new_comp_limit:
        over_limit_resources.append(
            {
                "resource": "competitors",
                "current": active_comps,
                "new_limit": new_comp_limit,
                "excess": active_comps - new_comp_limit,
                "policy": "Excess competitors will be paused (never deleted) at period end.",
            }
        )

    return {
        "change_type": "upgrade" if is_upgrade else "downgrade",
        "current_plan": curr_plan.code,
        "target_plan": target_plan.code,
        "current_amount_minor": curr_amt,
        "target_amount_minor": target_price.amount_minor,
        "currency": target_price.currency,
        "effective_timing": "immediate" if is_upgrade else "end_of_billing_period",
        "effective_date": (
            datetime.now(UTC).isoformat()
            if is_upgrade
            else (
                sub.current_period_end.isoformat()
                if sub.current_period_end
                else datetime.now(UTC).isoformat()
            )
        ),
        "over_limit_resources": over_limit_resources,
    }


def change_plan(
    db: Session, *, tenant: TenantContext, payload: PlanChangeRequest, settings: Settings
) -> dict[str, Any]:
    if not payload.confirm:
        raise BadRequestException("Explicit customer confirmation (confirm=true) is required.")
    preview = preview_plan_change(db, tenant=tenant, payload=payload, settings=settings)

    sub = (
        db.execute(
            select(Subscription)
            .where(Subscription.organization_id == tenant.organization_id)
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    target_plan = db.execute(
        select(Plan).where(Plan.code == payload.target_plan_code.lower(), Plan.status == "active")
    ).scalar_one()
    target_ver, target_price = _latest_plan_version_and_price(
        db, plan=target_plan, billing_interval=payload.billing_interval, settings=settings
    )

    now = datetime.now(UTC)
    prev_plan_id = sub.plan_id
    delta = target_price.amount_minor - preview["current_amount_minor"]

    if preview["change_type"] == "upgrade":
        if sub.provider_subscription_id:
            provider = get_payment_provider(settings, provider_override=sub.provider)
            provider.update_subscription(
                provider_subscription_id=sub.provider_subscription_id,
                new_provider_price_id=target_price.provider_price_id,
                proration=True,
            )
        sub.plan_id = target_plan.id
        sub.plan_version_id = target_ver.id
        sub.plan_price_id = target_price.id
        sub.pending_downgrade_plan_id = None
        sub.updated_at = now
        evt_type = "subscription_upgraded"
    else:
        sub.pending_downgrade_plan_id = target_plan.id
        sub.updated_at = now
        evt_type = "downgrade_scheduled"

    db.add(
        SubscriptionHistory(
            organization_id=tenant.organization_id,
            subscription_id=sub.id,
            event_type=evt_type,
            previous_status=sub.normalized_status,
            new_status=sub.normalized_status,
            previous_plan_id=prev_plan_id,
            new_plan_id=target_plan.id,
            mrr_delta_minor=delta if preview["change_type"] == "upgrade" else 0,
            metadata_json={"change_type": preview["change_type"]},
            actor_user_id=tenant.user.id,
            created_at=now,
        )
    )
    record_audit_event(
        db,
        action=f"billing.{evt_type}",
        resource_type="subscription",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=sub.id,
        metadata={"target_plan": target_plan.code},
    )
    db.commit()
    invalidate_entitlement_cache(settings, tenant.organization_id)
    return {**preview, "applied": True, "event_type": evt_type}


def cancel_subscription(
    db: Session,
    *,
    tenant: TenantContext,
    payload: CancelSubscriptionRequest,
    settings: Settings,
) -> dict[str, Any]:
    sub = (
        db.execute(
            select(Subscription)
            .where(Subscription.organization_id == tenant.organization_id)
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    if sub is None or sub.normalized_status in ("cancelled", "expired"):
        raise BadRequestException("No active subscription to cancel.")

    if sub.provider_subscription_id:
        provider = get_payment_provider(settings, provider_override=sub.provider)
        provider.cancel_subscription(
            provider_subscription_id=sub.provider_subscription_id,
            at_period_end=payload.at_period_end,
        )

    now = datetime.now(UTC)
    prev_st = sub.normalized_status
    if payload.at_period_end:
        sub.cancel_at_period_end = True
        sub.normalized_status = "cancellation_scheduled"
        sub.cancellation_effective_at = sub.current_period_end or now
    else:
        sub.cancel_at_period_end = False
        sub.normalized_status = "cancelled"
        sub.cancelled_at = now
        sub.cancellation_effective_at = now
    sub.updated_at = now

    db.add(
        SubscriptionHistory(
            organization_id=tenant.organization_id,
            subscription_id=sub.id,
            event_type=(
                "cancellation_scheduled" if payload.at_period_end else "subscription_cancelled"
            ),
            previous_status=prev_st,
            new_status=sub.normalized_status,
            previous_plan_id=sub.plan_id,
            new_plan_id=sub.plan_id,
            mrr_delta_minor=0,
            metadata_json={"reason": payload.reason or ""},
            actor_user_id=tenant.user.id,
            created_at=now,
        )
    )
    db.commit()
    invalidate_entitlement_cache(settings, tenant.organization_id)
    return {
        "subscription_id": str(sub.id),
        "normalized_status": sub.normalized_status,
        "cancellation_effective_at": (
            sub.cancellation_effective_at.isoformat() if sub.cancellation_effective_at else None
        ),
    }


def reactivate_subscription(
    db: Session, *, tenant: TenantContext, settings: Settings
) -> dict[str, Any]:
    sub = (
        db.execute(
            select(Subscription)
            .where(Subscription.organization_id == tenant.organization_id)
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    if sub is None or sub.normalized_status != "cancellation_scheduled":
        raise BadRequestException(
            "Only subscriptions scheduled for cancellation can be reactivated."
        )

    if sub.provider_subscription_id:
        provider = get_payment_provider(settings, provider_override=sub.provider)
        provider.reactivate_subscription(provider_subscription_id=sub.provider_subscription_id)

    now = datetime.now(UTC)
    sub.cancel_at_period_end = False
    sub.cancellation_effective_at = None
    sub.normalized_status = "active"
    sub.updated_at = now
    db.add(
        SubscriptionHistory(
            organization_id=tenant.organization_id,
            subscription_id=sub.id,
            event_type="subscription_reactivated",
            previous_status="cancellation_scheduled",
            new_status="active",
            previous_plan_id=sub.plan_id,
            new_plan_id=sub.plan_id,
            mrr_delta_minor=0,
            metadata_json={},
            actor_user_id=tenant.user.id,
            created_at=now,
        )
    )
    db.commit()
    invalidate_entitlement_cache(settings, tenant.organization_id)
    return {"subscription_id": str(sub.id), "normalized_status": "active"}


def start_trial(
    db: Session, *, tenant: TenantContext, payload: TrialStartRequest, settings: Settings
) -> dict[str, Any]:
    if not settings.billing_trial_enabled:
        raise BadRequestException("Free trials are currently disabled.")
    if not tenant.user.is_email_verified:
        raise BadRequestException("Verified email address is required to start a trial.")

    prior = (
        db.execute(
            select(Subscription).where(Subscription.organization_id == tenant.organization_id)
        )
        .scalars()
        .first()
    )
    if prior is not None:
        raise ConflictException("This organization is not eligible for another free trial.")

    seed_default_plans(db, settings)
    plan = db.execute(
        select(Plan).where(Plan.code == payload.plan_code.lower(), Plan.status == "active")
    ).scalar_one_or_none()
    if plan is None:
        raise NotFoundException("Trial plan not found.")
    ver, price = _latest_plan_version_and_price(
        db, plan=plan, billing_interval="monthly", settings=settings
    )

    now = datetime.now(UTC)
    trial_end = now + timedelta(days=settings.billing_trial_days)
    sub = Subscription(
        organization_id=tenant.organization_id,
        plan_id=plan.id,
        plan_version_id=ver.id,
        plan_price_id=price.id,
        provider="trial",
        provider_status="trialing",
        normalized_status="trialing",
        current_period_start=now,
        current_period_end=trial_end,
        trial_start=now,
        trial_end=trial_end,
        activated_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(sub)
    db.flush()
    db.add(
        SubscriptionHistory(
            organization_id=tenant.organization_id,
            subscription_id=sub.id,
            event_type="trial_started",
            previous_status=None,
            new_status="trialing",
            new_plan_id=plan.id,
            mrr_delta_minor=0,
            metadata_json={"trial_days": settings.billing_trial_days},
            actor_user_id=tenant.user.id,
            created_at=now,
        )
    )
    db.commit()
    invalidate_entitlement_cache(settings, tenant.organization_id)
    return {
        "subscription_id": str(sub.id),
        "plan_code": plan.code,
        "normalized_status": "trialing",
        "trial_end": trial_end.isoformat(),
    }


def create_portal_session(
    db: Session, *, tenant: TenantContext, settings: Settings
) -> dict[str, Any]:
    cust = _get_or_create_billing_customer(db, tenant=tenant, settings=settings)
    provider = get_payment_provider(settings)
    res = provider.create_billing_portal_session(
        provider_customer_id=cust.provider_customer_id,
        return_url=settings.billing_portal_return_url,
    )
    db.commit()
    return {"portal_url": res.portal_url, "provider": provider.provider_name}


def list_invoices(db: Session, *, tenant: TenantContext) -> list[dict[str, Any]]:
    rows = (
        db.execute(
            select(Invoice)
            .where(Invoice.organization_id == tenant.organization_id)
            .order_by(Invoice.created_at.desc())
            .limit(50)
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(i.id),
            "invoice_number": i.invoice_number,
            "total_minor": i.total_minor,
            "amount_paid_minor": i.amount_paid_minor,
            "currency": i.currency,
            "status": i.status,
            "invoice_url": i.invoice_url,
            "pdf_url": i.pdf_url,
            "created_at": i.created_at.isoformat(),
        }
        for i in rows
    ]


def list_payments(db: Session, *, tenant: TenantContext) -> list[dict[str, Any]]:
    rows = (
        db.execute(
            select(Payment)
            .where(Payment.organization_id == tenant.organization_id)
            .order_by(Payment.created_at.desc())
            .limit(50)
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(p.id),
            "amount_minor": p.amount_minor,
            "refunded_amount_minor": p.refunded_amount_minor,
            "currency": p.currency,
            "payment_status": p.payment_status,
            "paid_at": p.paid_at.isoformat() if p.paid_at else None,
            "failure_reason": p.failure_reason,
            "dispute_status": p.dispute_status,
            "created_at": p.created_at.isoformat(),
        }
        for p in rows
    ]
