"""Monitoring preferences, competitor overrides, collection contract, readiness & onboarding service."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings
from app.core.exceptions import BadRequestException, NotFoundException
from app.models.business_profile import BusinessProfile, OrganizationBrand, OrganizationMarket
from app.models.competitor import Competitor
from app.models.data_source import DataSource, OnboardingProgress, ReviewRequest, SourceSubscription
from app.models.monitoring import (
    CompetitorMonitoringOverride,
    IntelligenceCategory,
    MonitoringPreference,
)
from app.schemas.source_monitoring import (
    CollectionConfigurationContract,
    CollectionMarketContract,
    CollectionMonitoringContract,
    CollectionSourceContract,
    CompetitorOverrideItem,
    ConfigurationReadinessResponse,
    EffectiveMonitoringItem,
    IntelligenceCategoryResponse,
    MonitoringPreferenceItem,
    OnboardingStatusResponse,
)
from app.services.audit_service import record_audit_event
from app.services.business_profile_service import compute_business_profile_completeness
from app.services.source_service import _get_latest_policy, evaluate_source_eligibility

ONBOARDING_STEPS = (
    "business_info",
    "industry",
    "market",
    "own_brand",
    "competitors",
    "monitoring",
    "data_sources",
    "review",
)


def list_intelligence_categories(db: Session) -> list[IntelligenceCategoryResponse]:
    rows = (
        db.execute(
            select(IntelligenceCategory)
            .where(IntelligenceCategory.status == "active")
            .order_by(IntelligenceCategory.sort_order.asc())
        )
        .scalars()
        .all()
    )
    return [IntelligenceCategoryResponse.model_validate(r) for r in rows]


def get_workspace_monitoring_preferences(
    db: Session, *, tenant: TenantContext
) -> list[EffectiveMonitoringItem]:
    categories = (
        db.execute(
            select(IntelligenceCategory)
            .where(IntelligenceCategory.status == "active")
            .order_by(IntelligenceCategory.sort_order.asc())
        )
        .scalars()
        .all()
    )
    saved = {
        p.intelligence_category_id: p
        for p in db.execute(
            select(MonitoringPreference).where(
                MonitoringPreference.organization_id == tenant.organization_id
            )
        )
        .scalars()
        .all()
    }

    result: list[EffectiveMonitoringItem] = []
    for cat in categories:
        pref = saved.get(cat.id)
        result.append(
            EffectiveMonitoringItem(
                intelligence_category_id=cat.id,
                category_code=cat.code,
                category_name=cat.name,
                category_kind=cat.category_kind,
                is_enabled=pref.is_enabled if pref else True,
                desired_frequency=pref.desired_frequency if pref else "weekly",
                importance=pref.importance if pref else "medium",
                notification_preference=pref.notification_preference if pref else "weekly_digest",
                source_of_truth="workspace_default",
            )
        )
    return result


def put_workspace_monitoring_preferences(
    db: Session, *, tenant: TenantContext, items: list[MonitoringPreferenceItem]
) -> list[EffectiveMonitoringItem]:
    valid_cat_ids = set(
        db.execute(select(IntelligenceCategory.id).where(IntelligenceCategory.status == "active"))
        .scalars()
        .all()
    )
    now = datetime.now(UTC)

    for item in items:
        if item.intelligence_category_id not in valid_cat_ids:
            raise BadRequestException(
                f"Invalid or inactive intelligence category: {item.intelligence_category_id}"
            )
        existing = db.execute(
            select(MonitoringPreference).where(
                MonitoringPreference.organization_id == tenant.organization_id,
                MonitoringPreference.intelligence_category_id == item.intelligence_category_id,
            )
        ).scalar_one_or_none()
        if existing is None:
            db.add(
                MonitoringPreference(
                    organization_id=tenant.organization_id,
                    intelligence_category_id=item.intelligence_category_id,
                    is_enabled=item.is_enabled,
                    desired_frequency=item.desired_frequency,
                    importance=item.importance,
                    notification_preference=item.notification_preference,
                    created_at=now,
                    updated_at=now,
                )
            )
        else:
            existing.is_enabled = item.is_enabled
            existing.desired_frequency = item.desired_frequency
            existing.importance = item.importance
            existing.notification_preference = item.notification_preference
            existing.updated_at = now

    record_audit_event(
        db,
        action="monitoring_preferences.updated",
        resource_type="monitoring_preference",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        metadata={"updated_count": len(items)},
    )
    db.commit()
    return get_workspace_monitoring_preferences(db, tenant=tenant)


def get_effective_competitor_monitoring(
    db: Session, *, tenant: TenantContext, competitor_id: uuid.UUID
) -> list[EffectiveMonitoringItem]:
    comp = db.execute(
        select(Competitor).where(
            Competitor.id == competitor_id,
            Competitor.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if comp is None:
        raise NotFoundException("Competitor not found.")

    defaults = get_workspace_monitoring_preferences(db, tenant=tenant)
    overrides = {
        ov.intelligence_category_id: ov
        for ov in db.execute(
            select(CompetitorMonitoringOverride).where(
                CompetitorMonitoringOverride.organization_id == tenant.organization_id,
                CompetitorMonitoringOverride.competitor_id == competitor_id,
            )
        )
        .scalars()
        .all()
    }

    effective: list[EffectiveMonitoringItem] = []
    for item in defaults:
        ov = overrides.get(item.intelligence_category_id)
        if ov is not None:
            effective.append(
                EffectiveMonitoringItem(
                    intelligence_category_id=item.intelligence_category_id,
                    category_code=item.category_code,
                    category_name=item.category_name,
                    category_kind=item.category_kind,
                    is_enabled=ov.is_enabled,
                    desired_frequency=ov.desired_frequency,
                    importance=ov.importance,
                    notification_preference=item.notification_preference,
                    source_of_truth="competitor_override",
                )
            )
        else:
            effective.append(item)
    return effective


def put_competitor_monitoring_overrides(
    db: Session,
    *,
    tenant: TenantContext,
    competitor_id: uuid.UUID,
    items: list[CompetitorOverrideItem],
) -> list[EffectiveMonitoringItem]:
    comp = db.execute(
        select(Competitor).where(
            Competitor.id == competitor_id,
            Competitor.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if comp is None:
        raise NotFoundException("Competitor not found.")

    valid_cat_ids = set(
        db.execute(select(IntelligenceCategory.id).where(IntelligenceCategory.status == "active"))
        .scalars()
        .all()
    )
    now = datetime.now(UTC)

    for item in items:
        if item.intelligence_category_id not in valid_cat_ids:
            raise BadRequestException("Invalid or inactive intelligence category.")
        existing = db.execute(
            select(CompetitorMonitoringOverride).where(
                CompetitorMonitoringOverride.organization_id == tenant.organization_id,
                CompetitorMonitoringOverride.competitor_id == competitor_id,
                CompetitorMonitoringOverride.intelligence_category_id
                == item.intelligence_category_id,
            )
        ).scalar_one_or_none()
        if existing is None:
            db.add(
                CompetitorMonitoringOverride(
                    organization_id=tenant.organization_id,
                    competitor_id=competitor_id,
                    intelligence_category_id=item.intelligence_category_id,
                    is_enabled=item.is_enabled,
                    desired_frequency=item.desired_frequency,
                    importance=item.importance,
                    created_at=now,
                    updated_at=now,
                )
            )
        else:
            existing.is_enabled = item.is_enabled
            existing.desired_frequency = item.desired_frequency
            existing.importance = item.importance
            existing.updated_at = now

    db.commit()
    return get_effective_competitor_monitoring(db, tenant=tenant, competitor_id=competitor_id)


def reset_competitor_monitoring_overrides(
    db: Session, *, tenant: TenantContext, competitor_id: uuid.UUID
) -> list[EffectiveMonitoringItem]:
    comp = db.execute(
        select(Competitor).where(
            Competitor.id == competitor_id,
            Competitor.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if comp is None:
        raise NotFoundException("Competitor not found.")

    db.query(CompetitorMonitoringOverride).filter(
        CompetitorMonitoringOverride.organization_id == tenant.organization_id,
        CompetitorMonitoringOverride.competitor_id == competitor_id,
    ).delete()
    db.commit()
    return get_effective_competitor_monitoring(db, tenant=tenant, competitor_id=competitor_id)


# --- M03.35 Collection Configuration Contract (Internal Builder) ---


def build_collection_contracts(
    db: Session,
    *,
    tenant: TenantContext,
    settings: Settings,
    eligible_only: bool = True,
) -> list[CollectionConfigurationContract]:
    """Build versioned Pydantic collection contracts for future workers (excludes credentials/notes)."""
    subs = (
        db.execute(
            select(SourceSubscription).where(
                SourceSubscription.organization_id == tenant.organization_id,
                SourceSubscription.is_enabled.is_(True),
            )
        )
        .scalars()
        .all()
    )
    onboarding = db.execute(
        select(OnboardingProgress).where(
            OnboardingProgress.organization_id == tenant.organization_id
        )
    ).scalar_one_or_none()
    config_version = onboarding.configuration_version if onboarding else 1

    contracts: list[CollectionConfigurationContract] = []
    for sub in subs:
        src = db.execute(select(DataSource).where(DataSource.id == sub.data_source_id)).scalar_one()
        policy = _get_latest_policy(db, src.id)
        elig = evaluate_source_eligibility(source=src, policy=policy)
        if eligible_only and not elig.eligible:
            continue

        market = db.execute(
            select(OrganizationMarket).where(OrganizationMarket.id == sub.organization_market_id)
        ).scalar_one()

        comp = (
            db.execute(
                select(Competitor).where(Competitor.id == sub.competitor_id)
            ).scalar_one_or_none()
            if sub.competitor_id
            else None
        )

        if comp is not None:
            effective_mon = get_effective_competitor_monitoring(
                db, tenant=tenant, competitor_id=comp.id
            )
            priority = comp.priority
            brand_id = comp.brand_id
        else:
            effective_mon = get_workspace_monitoring_preferences(db, tenant=tenant)
            priority = "medium"
            brand_id = src.brand_id

        enabled_cats = [m.category_code for m in effective_mon if m.is_enabled]
        contracts.append(
            CollectionConfigurationContract(
                schema_version=settings.collection_config_schema_version,
                organization_id=tenant.organization_id,
                competitor_id=sub.competitor_id,
                brand_id=brand_id,
                market=CollectionMarketContract(
                    country_code=market.country_code,
                    language_code=market.language_code,
                    currency_code=market.currency_code,
                    timezone=market.timezone,
                ),
                source=CollectionSourceContract(
                    source_id=src.id,
                    source_type=src.source_type,
                    canonical_url=src.canonical_url,
                    collection_method=src.collection_method,
                    policy_version=elig.policy_version,
                    eligible=elig.eligible,
                ),
                monitoring=CollectionMonitoringContract(
                    categories=enabled_cats,
                    desired_frequency=sub.desired_frequency,
                    priority=priority,
                ),
                configuration_version=config_version,
            )
        )
    return contracts


# --- M03.36 Configuration Readiness & M03.37 Onboarding Progress ---


def evaluate_configuration_readiness(
    db: Session, *, tenant: TenantContext, settings: Settings
) -> ConfigurationReadinessResponse:
    completeness = compute_business_profile_completeness(db, tenant=tenant)
    profile = db.execute(
        select(BusinessProfile).where(BusinessProfile.organization_id == tenant.organization_id)
    ).scalar_one_or_none()

    primary_market = db.execute(
        select(OrganizationMarket).where(
            OrganizationMarket.organization_id == tenant.organization_id,
            OrganizationMarket.is_primary.is_(True),
            OrganizationMarket.status == "active",
        )
    ).scalar_one_or_none()

    own_brand_count = int(
        db.execute(
            select(func.count(OrganizationBrand.id)).where(
                OrganizationBrand.organization_id == tenant.organization_id,
                OrganizationBrand.association_status != "archived",
            )
        ).scalar_one()
        or 0
    )

    configured_competitors = int(
        db.execute(
            select(func.count(Competitor.id)).where(
                Competitor.organization_id == tenant.organization_id,
                Competitor.tracking_status != "archived",
            )
        ).scalar_one()
        or 0
    )

    enabled_prefs = [
        p for p in get_workspace_monitoring_preferences(db, tenant=tenant) if p.is_enabled
    ]

    subs = (
        db.execute(
            select(SourceSubscription).where(
                SourceSubscription.organization_id == tenant.organization_id,
                SourceSubscription.is_enabled.is_(True),
            )
        )
        .scalars()
        .all()
    )
    eligible_sources = 0
    for sub in subs:
        src = db.execute(select(DataSource).where(DataSource.id == sub.data_source_id)).scalar_one()
        policy = _get_latest_policy(db, src.id)
        if evaluate_source_eligibility(source=src, policy=policy).eligible:
            eligible_sources += 1

    pending_reviews = int(
        db.execute(
            select(func.count(ReviewRequest.id)).where(
                ReviewRequest.organization_id == tenant.organization_id,
                ReviewRequest.status.in_(["pending", "under_review"]),
            )
        ).scalar_one()
        or 0
    )

    checks = {
        "business_profile_valid": completeness.is_complete,
        "industry_selected": bool(profile and profile.primary_industry_id is not None),
        "primary_market_configured": primary_market is not None,
        "own_brand_configured": own_brand_count > 0 or bool(profile and profile.business_name),
        "competitors_configured": configured_competitors
        >= settings.min_competitors_for_collection_readiness,
        "monitoring_preferences_enabled": len(enabled_prefs) > 0,
        "eligible_source_available": eligible_sources > 0,
    }
    missing = [k for k, ok in checks.items() if not ok]

    business_onboarding_complete = (
        checks["business_profile_valid"]
        and checks["industry_selected"]
        and checks["primary_market_configured"]
        and checks["competitors_configured"]
        and checks["monitoring_preferences_enabled"]
    )
    collection_config_ready = business_onboarding_complete and checks["eligible_source_available"]

    return ConfigurationReadinessResponse(
        business_onboarding_complete=business_onboarding_complete,
        collection_config_ready=collection_config_ready,
        live_collection_operational=False,
        checks=checks,
        summary={
            "profile_completeness_pct": completeness.completion_percentage,
            "own_brand_count": own_brand_count,
            "competitor_count": configured_competitors,
            "configured_source_count": len(subs),
            "eligible_source_count": eligible_sources,
            "pending_review_count": pending_reviews,
            "enabled_category_count": len(enabled_prefs),
        },
        missing_items=missing,
    )


def _derive_completed_steps(readiness: ConfigurationReadinessResponse) -> list[str]:
    steps: list[str] = []
    c = readiness.checks
    if c["business_profile_valid"]:
        steps.append("business_info")
    if c["industry_selected"]:
        steps.append("industry")
    if c["primary_market_configured"]:
        steps.append("market")
    if c["own_brand_configured"]:
        steps.append("own_brand")
    if c["competitors_configured"]:
        steps.append("competitors")
    if c["monitoring_preferences_enabled"]:
        steps.append("monitoring")
    if (
        readiness.summary["configured_source_count"] > 0
        or readiness.summary["pending_review_count"] > 0
    ):
        steps.append("data_sources")
    return steps


def get_onboarding_status(
    db: Session, *, tenant: TenantContext, settings: Settings
) -> OnboardingStatusResponse:
    readiness = evaluate_configuration_readiness(db, tenant=tenant, settings=settings)
    derived_steps = _derive_completed_steps(readiness)

    progress = db.execute(
        select(OnboardingProgress).where(
            OnboardingProgress.organization_id == tenant.organization_id
        )
    ).scalar_one_or_none()
    now = datetime.now(UTC)
    if progress is None:
        progress = OnboardingProgress(
            organization_id=tenant.organization_id,
            current_step="business_info",
            completed_steps_json=derived_steps,
            status="in_progress" if derived_steps else "not_started",
            configuration_version=1,
            created_at=now,
            updated_at=now,
        )
        db.add(progress)
        db.commit()
    else:
        if progress.completed_steps_json != derived_steps:
            progress.completed_steps_json = derived_steps
            progress.updated_at = now
            db.commit()

    return OnboardingStatusResponse(
        organization_id=progress.organization_id,
        current_step=progress.current_step,
        completed_steps=derived_steps,
        status=progress.status,
        configuration_version=progress.configuration_version,
        completed_at=progress.completed_at,
        readiness=readiness,
    )


def update_onboarding_step(
    db: Session,
    *,
    tenant: TenantContext,
    step: str,
    next_step: str | None,
    settings: Settings,
) -> OnboardingStatusResponse:
    if step not in ONBOARDING_STEPS:
        raise BadRequestException(f"Invalid onboarding step: {step}")
    if next_step and next_step not in ONBOARDING_STEPS:
        raise BadRequestException(f"Invalid next onboarding step: {next_step}")

    readiness = evaluate_configuration_readiness(db, tenant=tenant, settings=settings)
    derived_steps = _derive_completed_steps(readiness)
    now = datetime.now(UTC)

    progress = db.execute(
        select(OnboardingProgress).where(
            OnboardingProgress.organization_id == tenant.organization_id
        )
    ).scalar_one_or_none()
    if progress is None:
        progress = OnboardingProgress(
            organization_id=tenant.organization_id,
            current_step=next_step or step,
            completed_steps_json=derived_steps,
            status="in_progress",
            configuration_version=1,
            created_at=now,
            updated_at=now,
        )
        db.add(progress)
    else:
        progress.current_step = next_step or step
        progress.completed_steps_json = derived_steps
        if progress.status == "not_started":
            progress.status = "in_progress"
        progress.configuration_version += 1
        progress.updated_at = now

    db.commit()
    return OnboardingStatusResponse(
        organization_id=progress.organization_id,
        current_step=progress.current_step,
        completed_steps=derived_steps,
        status=progress.status,
        configuration_version=progress.configuration_version,
        completed_at=progress.completed_at,
        readiness=readiness,
    )


def complete_onboarding(
    db: Session, *, tenant: TenantContext, settings: Settings
) -> OnboardingStatusResponse:
    """Idempotently complete business onboarding based on verified server-side configuration."""
    readiness = evaluate_configuration_readiness(db, tenant=tenant, settings=settings)
    if not readiness.business_onboarding_complete:
        raise BadRequestException(
            "Complete required business profile, industry, market, competitor, and monitoring steps before finishing onboarding."
        )

    derived_steps = _derive_completed_steps(readiness)
    now = datetime.now(UTC)
    progress = db.execute(
        select(OnboardingProgress).where(
            OnboardingProgress.organization_id == tenant.organization_id
        )
    ).scalar_one_or_none()

    already_completed = progress is not None and progress.status == "completed"
    if progress is None:
        progress = OnboardingProgress(
            organization_id=tenant.organization_id,
            current_step="review",
            completed_steps_json=derived_steps,
            status="completed",
            configuration_version=1,
            completed_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(progress)
    elif not already_completed:
        progress.current_step = "review"
        progress.completed_steps_json = derived_steps
        progress.status = "completed"
        progress.completed_at = now
        progress.configuration_version += 1
        progress.updated_at = now

    profile = db.execute(
        select(BusinessProfile).where(BusinessProfile.organization_id == tenant.organization_id)
    ).scalar_one_or_none()
    if profile is not None and profile.onboarding_status != "completed":
        profile.onboarding_status = "completed"
        profile.updated_at = now

    if not already_completed:
        record_audit_event(
            db,
            action="onboarding.completed",
            resource_type="onboarding_progress",
            actor_user_id=tenant.user.id,
            organization_id=tenant.organization_id,
            resource_id=progress.id,
        )
    db.commit()

    return OnboardingStatusResponse(
        organization_id=progress.organization_id,
        current_step=progress.current_step,
        completed_steps=derived_steps,
        status=progress.status,
        configuration_version=progress.configuration_version,
        completed_at=progress.completed_at,
        readiness=readiness,
    )
