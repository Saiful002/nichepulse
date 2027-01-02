"""Atomic Usage Tracking, Metered Ledger & Quota Reservation Service (M07.21-M07.30)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppException
from app.models.billing import Subscription, UsageCounter, UsageEvent, UsageReservation
from app.models.business_profile import OrganizationMarket
from app.models.competitor import Competitor
from app.models.competitor_discovery import AIUsageLog
from app.models.membership import OrganizationMember
from app.models.reporting import ReportRecipient, ReportSchedule
from app.services.entitlement_service import resolve_entitlements

METRIC_TO_LIMIT_KEY: dict[str, str] = {
    "on_demand_analysis": "on_demand_analysis_per_period",
    "reports_generated": "reports_per_period",
}


def get_authoritative_billing_period(
    db: Session, *, organization_id: uuid.UUID
) -> tuple[datetime, datetime, uuid.UUID | None]:
    """Return (period_start, period_end, subscription_id) from active subscription or rolling 30d."""
    sub = (
        db.execute(
            select(Subscription)
            .where(Subscription.organization_id == organization_id)
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    if sub and sub.current_period_start and sub.current_period_end:
        return sub.current_period_start, sub.current_period_end, sub.id
    now = datetime.now(UTC)
    month_start = datetime(now.year, now.month, 1, 0, 0, 0, tzinfo=UTC)
    return month_start, month_start + timedelta(days=30), (sub.id if sub else None)


def _get_or_create_counter(
    db: Session,
    *,
    organization_id: uuid.UUID,
    metric: str,
    period_start: datetime,
    period_end: datetime,
) -> UsageCounter:
    stmt = select(UsageCounter).where(
        UsageCounter.organization_id == organization_id,
        UsageCounter.metric == metric,
        UsageCounter.billing_period_start == period_start,
    )
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update()
    counter = db.execute(stmt).scalar_one_or_none()
    if counter is None:
        counter = UsageCounter(
            organization_id=organization_id,
            scope_type="organization",
            scope_id=organization_id,
            metric=metric,
            billing_period_start=period_start,
            billing_period_end=period_end,
            used_quantity=0,
            reserved_quantity=0,
            updated_at=datetime.now(UTC),
        )
        db.add(counter)
        db.flush()
    return counter


def reserve_usage(
    db: Session,
    *,
    organization_id: uuid.UUID,
    metric: str,
    quantity: int = 1,
    idempotency_key: str,
    settings: Settings,
    job_id: str | None = None,
) -> UsageReservation:
    """Atomically reserve quota under DB row lock before expensive processing (M07.24-25)."""
    existing = db.execute(
        select(UsageReservation).where(
            UsageReservation.organization_id == organization_id,
            UsageReservation.idempotency_key == idempotency_key,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    ent = resolve_entitlements(db, organization_id=organization_id, settings=settings)
    limit_key = METRIC_TO_LIMIT_KEY.get(metric, metric)
    limit_val = ent.get_limit(limit_key, default=0)

    p_start, p_end, _ = get_authoritative_billing_period(db, organization_id=organization_id)
    counter = _get_or_create_counter(
        db,
        organization_id=organization_id,
        metric=metric,
        period_start=p_start,
        period_end=p_end,
    )

    projected = counter.used_quantity + counter.reserved_quantity + quantity
    if projected > limit_val:
        raise AppException(
            status_code=429,
            code="USAGE_LIMIT_REACHED",
            message=f"Usage limit reached for '{metric}' ({counter.used_quantity}/{limit_val}).",
            field_errors={
                "metric": metric,
                "limit": limit_val,
                "used": counter.used_quantity + counter.reserved_quantity,
                "remaining": max(
                    0, limit_val - (counter.used_quantity + counter.reserved_quantity)
                ),
                "reset_at": p_end.isoformat(),
            },
        )

    now = datetime.now(UTC)
    counter.reserved_quantity += quantity
    counter.updated_at = now
    res = UsageReservation(
        organization_id=organization_id,
        usage_counter_id=counter.id,
        job_id=job_id,
        metric=metric,
        reserved_quantity=quantity,
        status="reserved",
        idempotency_key=idempotency_key,
        expires_at=now + timedelta(minutes=settings.billing_usage_reservation_ttl_minutes),
        created_at=now,
    )
    db.add(res)
    db.flush()
    return res


def commit_usage(
    db: Session,
    *,
    organization_id: uuid.UUID,
    reservation_id: uuid.UUID,
    resource_type: str | None = None,
    resource_id: str | None = None,
) -> UsageEvent:
    """Commit a reserved quota unit into the immutable UsageEvent ledger."""
    res = db.execute(
        select(UsageReservation).where(
            UsageReservation.id == reservation_id,
            UsageReservation.organization_id == organization_id,
        )
    ).scalar_one_or_none()
    if res is None:
        raise ValueError("Usage reservation not found.")

    idem = f"commit:{res.id}"
    existing_evt = db.execute(
        select(UsageEvent).where(
            UsageEvent.organization_id == organization_id,
            UsageEvent.idempotency_key == idem,
        )
    ).scalar_one_or_none()
    if existing_evt is not None:
        return existing_evt

    counter = db.execute(
        select(UsageCounter).where(UsageCounter.id == res.usage_counter_id)
    ).scalar_one()
    now = datetime.now(UTC)
    if res.status == "reserved":
        counter.reserved_quantity = max(0, counter.reserved_quantity - res.reserved_quantity)
        counter.used_quantity += res.reserved_quantity
        counter.updated_at = now
        res.status = "committed"
        res.committed_at = now

    _, _, sub_id = get_authoritative_billing_period(db, organization_id=organization_id)
    evt = UsageEvent(
        organization_id=organization_id,
        workspace_id=organization_id,
        subscription_id=sub_id,
        metric=res.metric,
        quantity=res.reserved_quantity,
        billing_period_start=counter.billing_period_start,
        billing_period_end=counter.billing_period_end,
        resource_type=resource_type,
        resource_id=resource_id,
        idempotency_key=idem,
        metadata_json={"reservation_id": str(res.id)},
        created_at=now,
    )
    db.add(evt)
    db.flush()
    return evt


def release_usage(db: Session, *, organization_id: uuid.UUID, reservation_id: uuid.UUID) -> bool:
    """Release reserved quota back to the counter when a job fails or is cancelled."""
    res = db.execute(
        select(UsageReservation).where(
            UsageReservation.id == reservation_id,
            UsageReservation.organization_id == organization_id,
        )
    ).scalar_one_or_none()
    if res is None or res.status != "reserved":
        return False
    counter = db.execute(
        select(UsageCounter).where(UsageCounter.id == res.usage_counter_id)
    ).scalar_one_or_none()
    now = datetime.now(UTC)
    if counter is not None:
        counter.reserved_quantity = max(0, counter.reserved_quantity - res.reserved_quantity)
        counter.updated_at = now
    res.status = "released"
    res.released_at = now
    db.flush()
    return True


def record_metered_usage_direct(
    db: Session,
    *,
    organization_id: uuid.UUID,
    metric: str,
    quantity: int = 1,
    idempotency_key: str,
    resource_type: str | None = None,
    resource_id: str | None = None,
) -> UsageEvent:
    """Idempotently record a metered usage event and increment the period counter."""
    existing = db.execute(
        select(UsageEvent).where(
            UsageEvent.organization_id == organization_id,
            UsageEvent.idempotency_key == idempotency_key,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    p_start, p_end, sub_id = get_authoritative_billing_period(db, organization_id=organization_id)
    counter = _get_or_create_counter(
        db,
        organization_id=organization_id,
        metric=metric,
        period_start=p_start,
        period_end=p_end,
    )
    now = datetime.now(UTC)
    counter.used_quantity += quantity
    counter.updated_at = now
    evt = UsageEvent(
        organization_id=organization_id,
        workspace_id=organization_id,
        subscription_id=sub_id,
        metric=metric,
        quantity=quantity,
        billing_period_start=p_start,
        billing_period_end=p_end,
        resource_type=resource_type,
        resource_id=resource_id,
        idempotency_key=idempotency_key,
        metadata_json={},
        created_at=now,
    )
    db.add(evt)
    db.flush()
    return evt


def get_usage_dashboard_summary(
    db: Session, *, organization_id: uuid.UUID, settings: Settings
) -> dict[str, Any]:
    """Return live resource counts + periodic quota consumption vs plan limits (M07.100)."""
    ent = resolve_entitlements(db, organization_id=organization_id, settings=settings)
    p_start, p_end, _ = get_authoritative_billing_period(db, organization_id=organization_id)

    active_comp = int(
        db.execute(
            select(func.count(Competitor.id)).where(
                Competitor.organization_id == organization_id,
                Competitor.tracking_status != "archived",
            )
        ).scalar_one()
        or 0
    )
    auto_comp = int(
        db.execute(
            select(func.count(Competitor.id)).where(
                Competitor.organization_id == organization_id,
                Competitor.tracking_status != "archived",
                Competitor.addition_method == "ai_discovery",
            )
        ).scalar_one()
        or 0
    )
    active_markets = int(
        db.execute(
            select(func.count(OrganizationMarket.id)).where(
                OrganizationMarket.organization_id == organization_id,
                OrganizationMarket.status == "active",
            )
        ).scalar_one()
        or 0
    )
    team_members = int(
        db.execute(
            select(func.count(OrganizationMember.id)).where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.status == "active",
            )
        ).scalar_one()
        or 0
    )
    active_schedules = int(
        db.execute(
            select(func.count(ReportSchedule.id)).where(
                ReportSchedule.organization_id == organization_id,
                ReportSchedule.enabled.is_(True),
                ReportSchedule.status == "active",
            )
        ).scalar_one()
        or 0
    )
    email_recipients = int(
        db.execute(
            select(func.count(ReportRecipient.id)).where(
                ReportRecipient.organization_id == organization_id,
                ReportRecipient.is_active.is_(True),
            )
        ).scalar_one()
        or 0
    )

    counters = {
        c.metric: c.used_quantity + c.reserved_quantity
        for c in db.execute(
            select(UsageCounter).where(
                UsageCounter.organization_id == organization_id,
                UsageCounter.billing_period_start == p_start,
            )
        )
        .scalars()
        .all()
    }

    ai_row = db.execute(
        select(
            func.count(AIUsageLog.id),
            func.coalesce(func.sum(AIUsageLog.input_tokens), 0),
            func.coalesce(func.sum(AIUsageLog.output_tokens), 0),
        ).where(
            AIUsageLog.organization_id == organization_id,
            AIUsageLog.created_at >= p_start,
        )
    ).one()

    def _item(used: int, limit_key: str) -> dict[str, Any]:
        lim = ent.get_limit(limit_key, 0)
        pct = min(100, int((used / lim) * 100)) if lim > 0 else (100 if used > 0 else 0)
        return {
            "used": used,
            "limit": lim,
            "remaining": max(0, lim - used),
            "percent": pct,
        }

    return {
        "plan_code": ent.plan_code,
        "plan_name": ent.plan_name,
        "billing_period_start": p_start.isoformat(),
        "billing_period_end": p_end.isoformat(),
        "resources": {
            "competitors": _item(active_comp, "competitors_per_workspace"),
            "auto_competitors": _item(auto_comp, "auto_competitors_per_workspace"),
            "markets": _item(active_markets, "markets_per_workspace"),
            "team_members": _item(team_members, "team_members_per_org"),
            "active_report_schedules": _item(active_schedules, "active_report_schedules"),
            "email_recipients": _item(email_recipients, "email_recipients"),
        },
        "periodic_quotas": {
            "on_demand_analysis": _item(
                counters.get("on_demand_analysis", 0), "on_demand_analysis_per_period"
            ),
            "reports_generated": _item(counters.get("reports_generated", 0), "reports_per_period"),
        },
        "gemini_usage": {
            "requests": int(ai_row[0] or 0),
            "input_tokens": int(ai_row[1] or 0),
            "output_tokens": int(ai_row[2] or 0),
        },
    }
