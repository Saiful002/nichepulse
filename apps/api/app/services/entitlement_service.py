"""Central Subscription Plan Catalog & Feature Entitlement Engine (M07.09-M07.20)."""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppException
from app.models.billing import (
    EntitlementOverride,
    Plan,
    PlanPrice,
    PlanVersion,
    Subscription,
)

logger = logging.getLogger(__name__)

ALL_FEATURE_KEYS: tuple[str, ...] = (
    "competitor_management",
    "automatic_competitor_discovery",
    "pricing_intelligence",
    "product_launch_intelligence",
    "market_trend_intelligence",
    "customer_sentiment",
    "customer_complaint_intelligence",
    "product_opportunities",
    "advertising_intelligence",
    "supplier_intelligence",
    "strategic_recommendations",
    "basic_reports",
    "advanced_reports",
    "custom_reports",
    "pdf_download",
    "scheduled_reports",
    "email_delivery",
    "multi_market",
    "multi_workspace",
    "team_management",
    "priority_processing",
)

DEFAULT_PLANS_SPEC: list[dict[str, Any]] = [
    {
        "code": "basic",
        "name": "Basic",
        "description": "Essential competitive monitoring and weekly intelligence reports for early-stage brands.",
        "display_order": 1,
        "amount_minor": 1900,
        "currency": "USD",
        "limits": {
            "workspaces": 1,
            "markets_per_workspace": 1,
            "competitors_per_workspace": 3,
            "auto_competitors_per_workspace": 2,
            "on_demand_analysis_per_period": 4,
            "reports_per_period": 5,
            "active_report_schedules": 1,
            "historical_access_days": 30,
            "email_recipients": 1,
            "team_members_per_org": 1,
        },
        "features": {
            "competitor_management": True,
            "automatic_competitor_discovery": True,
            "pricing_intelligence": True,
            "product_launch_intelligence": True,
            "market_trend_intelligence": True,
            "customer_sentiment": False,
            "customer_complaint_intelligence": False,
            "product_opportunities": True,
            "advertising_intelligence": False,
            "supplier_intelligence": False,
            "strategic_recommendations": True,
            "basic_reports": True,
            "advanced_reports": False,
            "custom_reports": False,
            "pdf_download": True,
            "scheduled_reports": True,
            "email_delivery": True,
            "multi_market": False,
            "multi_workspace": False,
            "team_management": False,
            "priority_processing": False,
        },
    },
    {
        "code": "professional",
        "name": "Professional",
        "description": "Full market intelligence, sentiment analysis, and recurring executive reports for growing brands.",
        "display_order": 2,
        "amount_minor": 4900,
        "currency": "USD",
        "limits": {
            "workspaces": 1,
            "markets_per_workspace": 1,
            "competitors_per_workspace": 5,
            "auto_competitors_per_workspace": 3,
            "on_demand_analysis_per_period": 15,
            "reports_per_period": 15,
            "active_report_schedules": 2,
            "historical_access_days": 90,
            "email_recipients": 3,
            "team_members_per_org": 2,
        },
        "features": {
            "competitor_management": True,
            "automatic_competitor_discovery": True,
            "pricing_intelligence": True,
            "product_launch_intelligence": True,
            "market_trend_intelligence": True,
            "customer_sentiment": True,
            "customer_complaint_intelligence": True,
            "product_opportunities": True,
            "advertising_intelligence": False,
            "supplier_intelligence": False,
            "strategic_recommendations": True,
            "basic_reports": True,
            "advanced_reports": True,
            "custom_reports": True,
            "pdf_download": True,
            "scheduled_reports": True,
            "email_delivery": True,
            "multi_market": False,
            "multi_workspace": False,
            "team_management": True,
            "priority_processing": False,
        },
    },
    {
        "code": "custom",
        "name": "Custom Competitor Monitoring",
        "description": "Personalized 10-competitor intelligence with advertising, supplier, and multi-market coverage.",
        "display_order": 3,
        "amount_minor": 9900,
        "currency": "USD",
        "limits": {
            "workspaces": 1,
            "markets_per_workspace": 2,
            "competitors_per_workspace": 10,
            "auto_competitors_per_workspace": 5,
            "on_demand_analysis_per_period": 40,
            "reports_per_period": 30,
            "active_report_schedules": 5,
            "historical_access_days": 180,
            "email_recipients": 5,
            "team_members_per_org": 5,
        },
        "features": {
            "competitor_management": True,
            "automatic_competitor_discovery": True,
            "pricing_intelligence": True,
            "product_launch_intelligence": True,
            "market_trend_intelligence": True,
            "customer_sentiment": True,
            "customer_complaint_intelligence": True,
            "product_opportunities": True,
            "advertising_intelligence": True,
            "supplier_intelligence": True,
            "strategic_recommendations": True,
            "basic_reports": True,
            "advanced_reports": True,
            "custom_reports": True,
            "pdf_download": True,
            "scheduled_reports": True,
            "email_delivery": True,
            "multi_market": True,
            "multi_workspace": False,
            "team_management": True,
            "priority_processing": True,
        },
    },
    {
        "code": "enterprise",
        "name": "Enterprise",
        "description": "Multi-workspace, multi-market competitive intelligence with high-volume reporting and priority processing.",
        "display_order": 4,
        "amount_minor": 29900,
        "currency": "USD",
        "limits": {
            "workspaces": 3,
            "markets_per_workspace": 5,
            "competitors_per_workspace": 10,
            "auto_competitors_per_workspace": 5,
            "on_demand_analysis_per_period": 100,
            "reports_per_period": 100,
            "active_report_schedules": 15,
            "historical_access_days": 365,
            "email_recipients": 15,
            "team_members_per_org": 15,
        },
        "features": {k: True for k in ALL_FEATURE_KEYS},
    },
]

TRIAL_LIMITS: dict[str, int] = {
    "workspaces": 1,
    "markets_per_workspace": 1,
    "competitors_per_workspace": 3,
    "auto_competitors_per_workspace": 2,
    "on_demand_analysis_per_period": 3,
    "reports_per_period": 1,
    "active_report_schedules": 1,
    "historical_access_days": 30,
    "email_recipients": 1,
    "team_members_per_org": 1,
}

DEVELOPMENT_UNLIMITED_LIMITS: dict[str, int] = {
    "workspaces": 5,
    "markets_per_workspace": 5,
    "competitors_per_workspace": 10,
    "auto_competitors_per_workspace": 5,
    "on_demand_analysis_per_period": 1000,
    "reports_per_period": 1000,
    "active_report_schedules": 50,
    "historical_access_days": 3650,
    "email_recipients": 50,
    "team_members_per_org": 50,
}


@dataclass(frozen=True)
class ResolvedEntitlements:
    organization_id: str
    plan_code: str
    plan_name: str
    subscription_status: str
    is_active: bool
    is_trial: bool
    in_grace_period: bool
    features: dict[str, bool] = field(default_factory=dict)
    limits: dict[str, int] = field(default_factory=dict)
    overrides_applied: list[str] = field(default_factory=list)

    def has_feature(self, feature_key: str) -> bool:
        return bool(self.features.get(feature_key, False))

    def get_limit(self, limit_key: str, default: int = 0) -> int:
        val = int(self.limits.get(limit_key, default))
        # Platform-wide non-negotiable ceilings (M07.10, M07.32)
        if limit_key == "competitors_per_workspace":
            return min(val, 10)
        if limit_key == "auto_competitors_per_workspace":
            return min(val, 5)
        return val

    def to_dict(self) -> dict[str, Any]:
        return {
            "organization_id": self.organization_id,
            "plan_code": self.plan_code,
            "plan_name": self.plan_name,
            "subscription_status": self.subscription_status,
            "is_active": self.is_active,
            "is_trial": self.is_trial,
            "in_grace_period": self.in_grace_period,
            "features": self.features,
            "limits": {k: self.get_limit(k) for k in self.limits},
            "overrides_applied": self.overrides_applied,
        }


def seed_default_plans(db: Session, settings: Settings) -> list[Plan]:
    """Idempotently seed the 4 commercial SignalIntel plans, v1 versions, and prices."""
    existing = {p.code: p for p in db.execute(select(Plan)).scalars().all()}
    now = datetime.now(UTC)
    created_any = False

    for spec in DEFAULT_PLANS_SPEC:
        if spec["code"] in existing:
            continue
        plan = Plan(
            code=spec["code"],
            name=spec["name"],
            description=spec["description"],
            status="active",
            display_order=spec["display_order"],
            created_at=now,
            updated_at=now,
        )
        db.add(plan)
        db.flush()
        ver = PlanVersion(
            plan_id=plan.id,
            version_number=1,
            entitlement_configuration_json={
                "features": spec["features"],
                "limits": spec["limits"],
            },
            effective_from=now,
            created_at=now,
        )
        db.add(ver)
        db.flush()
        price = PlanPrice(
            plan_version_id=ver.id,
            currency=spec["currency"],
            amount_minor=spec["amount_minor"],
            billing_interval="monthly",
            provider=settings.billing_provider,
            provider_product_id=f"prod_{settings.billing_provider}_{spec['code']}",
            provider_price_id=f"price_{settings.billing_provider}_{spec['code']}_monthly",
            environment=settings.billing_mode,
            is_active=True,
            created_at=now,
        )
        db.add(price)
        existing[plan.code] = plan
        created_any = True

    if created_any:
        db.commit()
    return sorted(existing.values(), key=lambda p: p.display_order)


def _cache_key(org_id: uuid.UUID) -> str:
    return f"signalintel:entitlements:{org_id}"


def invalidate_entitlement_cache(settings: Settings, organization_id: uuid.UUID) -> None:
    if settings.app_env == "test":
        return
    try:
        client = Redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1)
        client.delete(_cache_key(organization_id))
        client.close()
    except Exception:
        pass


def _minimum_plan_for_feature(feature_key: str) -> str:
    for spec in DEFAULT_PLANS_SPEC:
        if spec["features"].get(feature_key):
            return spec["code"]
    return "enterprise"


def resolve_entitlements(
    db: Session, *, organization_id: uuid.UUID, settings: Settings, use_cache: bool = True
) -> ResolvedEntitlements:
    """Resolve authoritative entitlements from PostgreSQL subscription + overrides (M07.15)."""
    if use_cache and settings.app_env != "test":
        try:
            client = Redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1)
            raw = client.get(_cache_key(organization_id))
            client.close()
            if raw:
                data = json.loads(raw)
                return ResolvedEntitlements(**data)
        except Exception:
            pass

    now = datetime.now(UTC)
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

    if sub is None:
        if not settings.billing_enabled:
            resolved = ResolvedEntitlements(
                organization_id=str(organization_id),
                plan_code="development_unlimited",
                plan_name="Development (Internal)",
                subscription_status="development",
                is_active=True,
                is_trial=False,
                in_grace_period=False,
                features={k: True for k in ALL_FEATURE_KEYS},
                limits=dict(DEVELOPMENT_UNLIMITED_LIMITS),
            )
        else:
            resolved = ResolvedEntitlements(
                organization_id=str(organization_id),
                plan_code="none",
                plan_name="No Active Plan",
                subscription_status="none",
                is_active=False,
                is_trial=False,
                in_grace_period=False,
                features={k: False for k in ALL_FEATURE_KEYS},
                limits={k: 0 for k in DEVELOPMENT_UNLIMITED_LIMITS},
            )
    else:
        plan = db.execute(select(Plan).where(Plan.id == sub.plan_id)).scalar_one_or_none()
        ver = db.execute(
            select(PlanVersion).where(PlanVersion.id == sub.plan_version_id)
        ).scalar_one_or_none()
        cfg = (ver.entitlement_configuration_json if ver else {}) or {}
        base_features = dict(cfg.get("features") or {})
        base_limits = dict(cfg.get("limits") or {})

        in_grace = bool(
            sub.normalized_status == "past_due"
            and sub.grace_period_end is not None
            and (
                sub.grace_period_end
                if sub.grace_period_end.tzinfo
                else sub.grace_period_end.replace(tzinfo=UTC)
            )
            >= now
        )
        is_trial = sub.normalized_status == "trialing"
        is_active = (
            sub.normalized_status in ("active", "trialing", "cancellation_scheduled") or in_grace
        )

        if is_trial:
            base_limits = {**base_limits, **TRIAL_LIMITS}

        if not is_active:
            base_features = {k: False for k in ALL_FEATURE_KEYS}
            base_limits = {k: 0 for k in base_limits}

        resolved = ResolvedEntitlements(
            organization_id=str(organization_id),
            plan_code=plan.code if plan else "unknown",
            plan_name=plan.name if plan else "Subscription",
            subscription_status=sub.normalized_status,
            is_active=is_active,
            is_trial=is_trial,
            in_grace_period=in_grace,
            features=base_features,
            limits=base_limits,
        )

    # Apply active administrative entitlement overrides (M07.94)
    overrides = (
        db.execute(
            select(EntitlementOverride).where(
                EntitlementOverride.organization_id == organization_id,
                EntitlementOverride.is_active.is_(True),
            )
        )
        .scalars()
        .all()
    )
    if overrides:
        feats = dict(resolved.features)
        lims = dict(resolved.limits)
        applied: list[str] = []
        for ov in overrides:
            if ov.expires_at is not None:
                exp = ov.expires_at if ov.expires_at.tzinfo else ov.expires_at.replace(tzinfo=UTC)
                if exp < now:
                    continue
            val = ov.override_value_json or {}
            if "enabled" in val:
                feats[ov.feature_key] = bool(val["enabled"])
                applied.append(ov.feature_key)
            if "limit" in val:
                lims[ov.feature_key] = int(val["limit"])
                applied.append(ov.feature_key)
        resolved = ResolvedEntitlements(
            organization_id=resolved.organization_id,
            plan_code=resolved.plan_code,
            plan_name=resolved.plan_name,
            subscription_status=resolved.subscription_status,
            is_active=resolved.is_active or bool(applied),
            is_trial=resolved.is_trial,
            in_grace_period=resolved.in_grace_period,
            features=feats,
            limits=lims,
            overrides_applied=applied,
        )

    if use_cache and settings.app_env != "test":
        try:
            client = Redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1)
            client.setex(
                _cache_key(organization_id),
                settings.billing_entitlement_cache_ttl_seconds,
                json.dumps(resolved.to_dict()),
            )
            client.close()
        except Exception:
            pass

    return resolved


def require_feature(
    db: Session, *, organization_id: uuid.UUID, feature_key: str, settings: Settings
) -> ResolvedEntitlements:
    """Enforce feature entitlement server-side with structured FEATURE_NOT_INCLUDED error (M07.20)."""
    ent = resolve_entitlements(db, organization_id=organization_id, settings=settings)
    if not ent.has_feature(feature_key):
        req_plan = _minimum_plan_for_feature(feature_key)
        raise AppException(
            status_code=403,
            code="FEATURE_NOT_INCLUDED",
            message=f"'{feature_key.replace('_', ' ').title()}' is not included in your current plan ({ent.plan_name}).",
            field_errors={
                "feature": feature_key,
                "current_plan": ent.plan_code,
                "required_plan": req_plan,
            },
        )
    return ent
