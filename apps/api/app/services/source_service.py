"""Data Source registry, versioned Source Policies, fail-closed eligibility, subscriptions & review queue."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.db.tenant_context import set_tenant_context
from app.models.business_profile import OrganizationMarket
from app.models.competitor import Competitor
from app.models.data_source import DataSource, ReviewRequest, SourcePolicy, SourceSubscription
from app.schemas.industry_brand import BrandCreateRequest
from app.schemas.source_monitoring import (
    DataSourceCreateRequest,
    DataSourceResponse,
    DataSourceUpdateRequest,
    ReviewRequestCreate,
    ReviewRequestResponse,
    SourceEligibilityResponse,
    SourcePolicyAdminResponse,
    SourcePolicyCreateRequest,
    SourcePolicySummary,
    SourceSubscriptionCreateRequest,
    SourceSubscriptionResponse,
    SourceSubscriptionUpdateRequest,
)
from app.services import brand_service
from app.services.audit_service import record_audit_event
from app.utils.market_validation import (
    validate_country_code,
    validate_currency_code,
    validate_language_code,
)
from app.utils.url_normalization import normalize_website_url


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _is_postgresql(db: Session) -> bool:
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "postgresql"


def _get_latest_policy(db: Session, data_source_id: uuid.UUID) -> SourcePolicy | None:
    return db.execute(
        select(SourcePolicy)
        .where(SourcePolicy.data_source_id == data_source_id)
        .order_by(SourcePolicy.policy_version.desc())
        .limit(1)
    ).scalar_one_or_none()


def _to_policy_summary(policy: SourcePolicy | None) -> SourcePolicySummary | None:
    if policy is None:
        return None
    return SourcePolicySummary(
        policy_version=policy.policy_version,
        access_policy_status=policy.access_policy_status,
        robots_status=policy.robots_status,
        terms_review_status=policy.terms_review_status,
        license_status=policy.license_status,
        allowed_collection_methods=list(policy.allowed_collection_methods_json or []),
        permitted_data_categories=list(policy.permitted_data_categories_json or []),
        reuse_scope=policy.reuse_scope,
        reviewed_at=policy.reviewed_at,
        review_expires_at=policy.review_expires_at,
    )


def _to_source_response(db: Session, src: DataSource) -> DataSourceResponse:
    latest = _get_latest_policy(db, src.id)
    return DataSourceResponse(
        id=src.id,
        brand_id=src.brand_id,
        source_name=src.source_name,
        source_type=src.source_type,
        canonical_url=src.canonical_url,
        domain=src.domain,
        market_country_code=src.market_country_code,
        language_code=src.language_code,
        currency_code=src.currency_code,
        collection_method=src.collection_method,
        verification_status=src.verification_status,
        lifecycle_status=src.lifecycle_status,
        current_policy=_to_policy_summary(latest),
        created_at=src.created_at,
        updated_at=src.updated_at,
    )


def evaluate_source_eligibility(
    *,
    source: DataSource,
    policy: SourcePolicy | None,
    requested_method: str | None = None,
    requested_category: str | None = None,
    required_reuse_scope: str | None = None,
) -> SourceEligibilityResponse:
    """Deterministic fail-closed source eligibility evaluator (M03.29)."""
    now = datetime.now(UTC)

    if source.lifecycle_status != "approved":
        return SourceEligibilityResponse(
            eligible=False,
            reason_code="source_not_approved",
            reason_message=f"Data source lifecycle status is '{source.lifecycle_status}', not 'approved'.",
            policy_version=policy.policy_version if policy else None,
            evaluated_at=now,
        )

    if policy is None:
        return SourceEligibilityResponse(
            eligible=False,
            reason_code="missing_policy",
            reason_message="No reviewed source policy exists; unknown sources fail closed.",
            policy_version=None,
            evaluated_at=now,
        )

    if policy.access_policy_status not in ("allowed", "allowed_with_conditions"):
        return SourceEligibilityResponse(
            eligible=False,
            reason_code=f"policy_{policy.access_policy_status}",
            reason_message=f"Access policy status is '{policy.access_policy_status}'.",
            policy_version=policy.policy_version,
            evaluated_at=now,
        )

    if policy.review_expires_at is None or _ensure_utc(policy.review_expires_at) <= now:
        return SourceEligibilityResponse(
            eligible=False,
            reason_code="policy_review_expired",
            reason_message="Source policy review has expired or lacks an expiration date.",
            policy_version=policy.policy_version,
            evaluated_at=now,
        )

    method_to_check = requested_method or source.collection_method
    allowed_methods = list(policy.allowed_collection_methods_json or [])
    if method_to_check == "not_configured" or method_to_check not in allowed_methods:
        return SourceEligibilityResponse(
            eligible=False,
            reason_code="collection_method_not_permitted",
            reason_message=f"Collection method '{method_to_check}' is not permitted by policy.",
            policy_version=policy.policy_version,
            evaluated_at=now,
        )

    if requested_category:
        permitted_cats = list(policy.permitted_data_categories_json or [])
        if requested_category not in permitted_cats:
            return SourceEligibilityResponse(
                eligible=False,
                reason_code="category_not_permitted",
                reason_message=f"Category '{requested_category}' is not permitted by policy.",
                policy_version=policy.policy_version,
                evaluated_at=now,
            )

    if required_reuse_scope and policy.reuse_scope != required_reuse_scope:
        if not (
            required_reuse_scope == "tenant_specific_only"
            and policy.reuse_scope == "global_reuse_permitted"
        ):
            return SourceEligibilityResponse(
                eligible=False,
                reason_code="incompatible_reuse_scope",
                reason_message=f"Policy reuse scope '{policy.reuse_scope}' does not allow '{required_reuse_scope}'.",
                policy_version=policy.policy_version,
                evaluated_at=now,
            )

    return SourceEligibilityResponse(
        eligible=True,
        reason_code="eligible",
        reason_message="Source configuration satisfies current access policy criteria.",
        policy_version=policy.policy_version,
        evaluated_at=now,
    )


# --- Global Data Sources ---


def list_data_sources(
    db: Session,
    *,
    brand_id: uuid.UUID | None = None,
    source_type: str | None = None,
    approved_only: bool = True,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[DataSourceResponse], int]:
    stmt = select(DataSource)
    if approved_only:
        stmt = stmt.where(DataSource.lifecycle_status == "approved")
    if brand_id:
        stmt = stmt.where(DataSource.brand_id == brand_id)
    if source_type:
        stmt = stmt.where(DataSource.source_type == source_type)

    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one() or 0)
    rows = (
        db.execute(
            stmt.order_by(DataSource.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return [_to_source_response(db, s) for s in rows], total


def get_data_source(
    db: Session, *, data_source_id: uuid.UUID, approved_only: bool = True
) -> DataSourceResponse:
    stmt = select(DataSource).where(DataSource.id == data_source_id)
    if approved_only:
        stmt = stmt.where(DataSource.lifecycle_status == "approved")
    src = db.execute(stmt).scalar_one_or_none()
    if src is None:
        raise NotFoundException("Data source not found.")
    return _to_source_response(db, src)


def create_data_source(
    db: Session, *, actor_user_id: uuid.UUID, payload: DataSourceCreateRequest
) -> DataSourceResponse:
    canonical_url, normalized_url, domain = normalize_website_url(payload.canonical_url)
    country = (
        validate_country_code(payload.market_country_code) if payload.market_country_code else None
    )
    language = validate_language_code(payload.language_code) if payload.language_code else None
    currency = validate_currency_code(payload.currency_code) if payload.currency_code else None

    now = datetime.now(UTC)
    src = DataSource(
        brand_id=payload.brand_id,
        source_name=payload.source_name.strip(),
        source_type=payload.source_type,
        canonical_url=canonical_url,
        normalized_url=normalized_url,
        domain=domain,
        market_country_code=country,
        language_code=language,
        currency_code=currency,
        collection_method=payload.collection_method,
        verification_status=payload.verification_status,
        lifecycle_status=payload.lifecycle_status,
        created_at=now,
        updated_at=now,
    )
    db.add(src)
    db.flush()

    # Always initialize version 1 policy as fail-closed 'unknown'
    db.add(
        SourcePolicy(
            data_source_id=src.id,
            policy_version=1,
            access_policy_status="unknown",
            robots_status="unknown",
            terms_review_status="unknown",
            license_status="unknown",
            allowed_collection_methods_json=[],
            permitted_data_categories_json=[],
            reuse_scope="unknown",
            created_at=now,
        )
    )
    record_audit_event(
        db,
        action="admin.data_source_created",
        resource_type="data_source",
        actor_user_id=actor_user_id,
        resource_id=src.id,
        metadata={"domain": domain, "source_type": src.source_type},
    )
    db.commit()
    return _to_source_response(db, src)


def update_data_source(
    db: Session,
    *,
    actor_user_id: uuid.UUID,
    data_source_id: uuid.UUID,
    payload: DataSourceUpdateRequest,
) -> DataSourceResponse:
    src = db.execute(select(DataSource).where(DataSource.id == data_source_id)).scalar_one_or_none()
    if src is None:
        raise NotFoundException("Data source not found.")

    if payload.source_name is not None:
        src.source_name = payload.source_name.strip()
    if payload.source_type is not None:
        src.source_type = payload.source_type
    if payload.collection_method is not None:
        src.collection_method = payload.collection_method
    if payload.verification_status is not None:
        src.verification_status = payload.verification_status
    if payload.lifecycle_status is not None:
        src.lifecycle_status = payload.lifecycle_status
    src.updated_at = datetime.now(UTC)

    record_audit_event(
        db,
        action="admin.data_source_updated",
        resource_type="data_source",
        actor_user_id=actor_user_id,
        resource_id=src.id,
        metadata={"lifecycle_status": src.lifecycle_status},
    )
    db.commit()
    return _to_source_response(db, src)


def create_source_policy_version(
    db: Session,
    *,
    actor_user_id: uuid.UUID,
    data_source_id: uuid.UUID,
    payload: SourcePolicyCreateRequest,
    settings: Settings,
) -> SourcePolicyAdminResponse:
    src = db.execute(select(DataSource).where(DataSource.id == data_source_id)).scalar_one_or_none()
    if src is None:
        raise NotFoundException("Data source not found.")

    latest = _get_latest_policy(db, data_source_id)
    next_version = (latest.policy_version + 1) if latest else 1
    now = datetime.now(UTC)
    expires_at = payload.review_expires_at or (
        now + timedelta(days=settings.source_policy_review_validity_days)
    )

    policy_ref = None
    if payload.policy_reference_url:
        policy_ref, _, _ = normalize_website_url(payload.policy_reference_url)

    policy = SourcePolicy(
        data_source_id=data_source_id,
        policy_version=next_version,
        access_policy_status=payload.access_policy_status,
        robots_status=payload.robots_status,
        terms_review_status=payload.terms_review_status,
        license_status=payload.license_status,
        allowed_collection_methods_json=list(payload.allowed_collection_methods),
        permitted_data_categories_json=list(payload.permitted_data_categories),
        reuse_scope=payload.reuse_scope,
        policy_reference_url=policy_ref,
        reviewed_by_user_id=actor_user_id,
        reviewed_at=now,
        review_expires_at=expires_at,
        review_notes=payload.review_notes.strip(),
        created_at=now,
    )
    db.add(policy)
    db.flush()

    record_audit_event(
        db,
        action="source_policy.reviewed",
        resource_type="source_policy",
        actor_user_id=actor_user_id,
        resource_id=policy.id,
        metadata={
            "data_source_id": str(data_source_id),
            "policy_version": next_version,
            "access_policy_status": policy.access_policy_status,
        },
    )
    db.commit()
    return SourcePolicyAdminResponse(
        id=policy.id,
        data_source_id=policy.data_source_id,
        policy_version=policy.policy_version,
        access_policy_status=policy.access_policy_status,
        robots_status=policy.robots_status,
        terms_review_status=policy.terms_review_status,
        license_status=policy.license_status,
        allowed_collection_methods=list(policy.allowed_collection_methods_json),
        permitted_data_categories=list(policy.permitted_data_categories_json),
        reuse_scope=policy.reuse_scope,
        policy_reference_url=policy.policy_reference_url,
        reviewed_by_user_id=policy.reviewed_by_user_id,
        reviewed_at=policy.reviewed_at,
        review_expires_at=policy.review_expires_at,
        review_notes=policy.review_notes,
        created_at=policy.created_at,
    )


# --- Tenant Source Subscriptions ---


def _hydrate_subscription(db: Session, sub: SourceSubscription) -> SourceSubscriptionResponse:
    src = db.execute(select(DataSource).where(DataSource.id == sub.data_source_id)).scalar_one()
    policy = _get_latest_policy(db, src.id)
    elig = evaluate_source_eligibility(source=src, policy=policy)
    return SourceSubscriptionResponse(
        id=sub.id,
        organization_id=sub.organization_id,
        competitor_id=sub.competitor_id,
        data_source_id=sub.data_source_id,
        source_name=src.source_name,
        source_type=src.source_type,
        domain=src.domain,
        collection_method=src.collection_method,
        policy_status=policy.access_policy_status if policy else "unknown",
        organization_market_id=sub.organization_market_id,
        is_enabled=sub.is_enabled,
        desired_frequency=sub.desired_frequency,
        configuration_status=sub.configuration_status,
        eligible=elig.eligible,
        created_at=sub.created_at,
        updated_at=sub.updated_at,
    )


def list_source_subscriptions(
    db: Session, *, tenant: TenantContext, competitor_id: uuid.UUID | None = None
) -> list[SourceSubscriptionResponse]:
    stmt = select(SourceSubscription).where(
        SourceSubscription.organization_id == tenant.organization_id
    )
    if competitor_id:
        stmt = stmt.where(SourceSubscription.competitor_id == competitor_id)
    rows = db.execute(stmt.order_by(SourceSubscription.created_at.desc())).scalars().all()
    return [_hydrate_subscription(db, r) for r in rows]


def create_source_subscription(
    db: Session,
    *,
    tenant: TenantContext,
    payload: SourceSubscriptionCreateRequest,
    settings: Settings,
) -> SourceSubscriptionResponse:
    count = int(
        db.execute(
            select(func.count(SourceSubscription.id)).where(
                SourceSubscription.organization_id == tenant.organization_id
            )
        ).scalar_one()
        or 0
    )
    if count >= settings.max_configured_sources_per_workspace:
        raise BadRequestException(
            f"Maximum configured sources limit ({settings.max_configured_sources_per_workspace}) reached."
        )

    src = db.execute(
        select(DataSource).where(
            DataSource.id == payload.data_source_id,
            DataSource.lifecycle_status == "approved",
        )
    ).scalar_one_or_none()
    if src is None:
        raise BadRequestException("Only approved global data sources can be configured.")

    market = db.execute(
        select(OrganizationMarket).where(
            OrganizationMarket.id == payload.organization_market_id,
            OrganizationMarket.organization_id == tenant.organization_id,
            OrganizationMarket.status == "active",
        )
    ).scalar_one_or_none()
    if market is None:
        raise BadRequestException("Selected market is invalid for this workspace.")

    if payload.competitor_id is not None:
        comp = db.execute(
            select(Competitor).where(
                Competitor.id == payload.competitor_id,
                Competitor.organization_id == tenant.organization_id,
            )
        ).scalar_one_or_none()
        if comp is None:
            raise BadRequestException("Selected competitor does not belong to this workspace.")

    dup = db.execute(
        select(SourceSubscription).where(
            SourceSubscription.organization_id == tenant.organization_id,
            SourceSubscription.data_source_id == src.id,
            SourceSubscription.organization_market_id == market.id,
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictException("This data source is already configured for the selected market.")

    now = datetime.now(UTC)
    sub = SourceSubscription(
        organization_id=tenant.organization_id,
        competitor_id=payload.competitor_id,
        data_source_id=src.id,
        organization_market_id=market.id,
        is_enabled=payload.is_enabled,
        desired_frequency=payload.desired_frequency,
        configuration_status="configured",
        created_at=now,
        updated_at=now,
    )
    db.add(sub)
    db.flush()
    record_audit_event(
        db,
        action="source_subscription.configured",
        resource_type="source_subscription",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=sub.id,
        metadata={"data_source_id": str(src.id)},
    )
    db.commit()
    return _hydrate_subscription(db, sub)


def update_source_subscription(
    db: Session,
    *,
    tenant: TenantContext,
    subscription_id: uuid.UUID,
    payload: SourceSubscriptionUpdateRequest,
) -> SourceSubscriptionResponse:
    sub = db.execute(
        select(SourceSubscription).where(
            SourceSubscription.id == subscription_id,
            SourceSubscription.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if sub is None:
        raise NotFoundException("Source subscription not found.")

    if payload.is_enabled is not None:
        sub.is_enabled = payload.is_enabled
    if payload.desired_frequency is not None:
        sub.desired_frequency = payload.desired_frequency
    sub.updated_at = datetime.now(UTC)
    db.commit()
    return _hydrate_subscription(db, sub)


def delete_source_subscription(
    db: Session, *, tenant: TenantContext, subscription_id: uuid.UUID
) -> None:
    sub = db.execute(
        select(SourceSubscription).where(
            SourceSubscription.id == subscription_id,
            SourceSubscription.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if sub is None:
        raise NotFoundException("Source subscription not found.")
    db.delete(sub)
    db.commit()


def check_subscription_eligibility(
    db: Session, *, tenant: TenantContext, subscription_id: uuid.UUID
) -> SourceEligibilityResponse:
    sub = db.execute(
        select(SourceSubscription).where(
            SourceSubscription.id == subscription_id,
            SourceSubscription.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if sub is None:
        raise NotFoundException("Source subscription not found.")
    src = db.execute(select(DataSource).where(DataSource.id == sub.data_source_id)).scalar_one()
    policy = _get_latest_policy(db, src.id)
    return evaluate_source_eligibility(source=src, policy=policy)


# --- Customer & Admin Review Requests ---


def create_review_request(
    db: Session, *, tenant: TenantContext, payload: ReviewRequestCreate
) -> ReviewRequestResponse:
    sanitized_payload = dict(payload.submitted_payload)
    if payload.request_type == "new_data_source":
        raw_url = sanitized_payload.get("url") or sanitized_payload.get("canonical_url")
        if not raw_url or not isinstance(raw_url, str):
            raise BadRequestException(
                "A valid website URL is required for a new_data_source request."
            )
        canonical, _, domain = normalize_website_url(raw_url)
        sanitized_payload["canonical_url"] = canonical
        sanitized_payload["domain"] = domain
    elif payload.request_type == "new_brand":
        if not sanitized_payload.get("brand_name"):
            raise BadRequestException("brand_name is required for a new_brand request.")
        if sanitized_payload.get("website_url"):
            canonical, _, domain = normalize_website_url(str(sanitized_payload["website_url"]))
            sanitized_payload["website_url"] = canonical
            sanitized_payload["domain"] = domain

    now = datetime.now(UTC)
    req = ReviewRequest(
        organization_id=tenant.organization_id,
        requested_by_user_id=tenant.user.id,
        request_type=payload.request_type,
        target_resource_id=payload.target_resource_id,
        submitted_payload_json=sanitized_payload,
        status="pending",
        created_at=now,
        updated_at=now,
    )
    db.add(req)
    db.flush()
    record_audit_event(
        db,
        action="review_request.submitted",
        resource_type="review_request",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=req.id,
        metadata={"request_type": req.request_type},
    )
    db.commit()
    return ReviewRequestResponse.model_validate(req)


def list_tenant_review_requests(
    db: Session, *, tenant: TenantContext
) -> list[ReviewRequestResponse]:
    rows = (
        db.execute(
            select(ReviewRequest)
            .where(ReviewRequest.organization_id == tenant.organization_id)
            .order_by(ReviewRequest.created_at.desc())
        )
        .scalars()
        .all()
    )
    return [ReviewRequestResponse.model_validate(r) for r in rows]


def cancel_tenant_review_request(
    db: Session, *, tenant: TenantContext, request_id: uuid.UUID
) -> ReviewRequestResponse:
    req = db.execute(
        select(ReviewRequest).where(
            ReviewRequest.id == request_id,
            ReviewRequest.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if req is None:
        raise NotFoundException("Review request not found.")
    if req.status != "pending":
        raise BadRequestException("Only pending review requests can be cancelled.")
    req.status = "cancelled"
    req.updated_at = datetime.now(UTC)
    db.commit()
    return ReviewRequestResponse.model_validate(req)


def admin_list_review_requests(
    db: Session,
    *,
    admin_user_id: uuid.UUID,
    status_filter: str | None = None,
    request_type: str | None = None,
) -> list[ReviewRequestResponse]:
    set_tenant_context(db, user_id=admin_user_id)
    if _is_postgresql(db):
        rows = (
            db.execute(
                text("SELECT * FROM admin_list_review_requests(:status, :req_type)"),
                {"status": status_filter, "req_type": request_type},
            )
            .mappings()
            .all()
        )
        return [ReviewRequestResponse(**dict(r)) for r in rows]

    stmt = select(ReviewRequest)
    if status_filter:
        stmt = stmt.where(ReviewRequest.status == status_filter)
    if request_type:
        stmt = stmt.where(ReviewRequest.request_type == request_type)
    rows = db.execute(stmt.order_by(ReviewRequest.created_at.desc())).scalars().all()
    return [ReviewRequestResponse.model_validate(r) for r in rows]


def _admin_bind_review_request_org(
    db: Session, *, admin_user_id: uuid.UUID, request_id: uuid.UUID
) -> ReviewRequest:
    set_tenant_context(db, user_id=admin_user_id)
    if _is_postgresql(db):
        org_id = db.execute(
            text("SELECT admin_get_review_request_org(:req_id)"),
            {"req_id": str(request_id)},
        ).scalar_one_or_none()
        if org_id is None:
            raise NotFoundException("Review request not found.")
        set_tenant_context(db, organization_id=uuid.UUID(str(org_id)), user_id=admin_user_id)

    req = db.execute(
        select(ReviewRequest).where(ReviewRequest.id == request_id)
    ).scalar_one_or_none()
    if req is None:
        raise NotFoundException("Review request not found.")
    return req


def admin_approve_review_request(
    db: Session, *, admin_user_id: uuid.UUID, request_id: uuid.UUID, reviewer_notes: str
) -> ReviewRequestResponse:
    req = _admin_bind_review_request_org(db, admin_user_id=admin_user_id, request_id=request_id)
    if req.status not in ("pending", "under_review"):
        raise BadRequestException("Review request is already finalized.")

    resolved_id: uuid.UUID | None = None
    payload = req.submitted_payload_json or {}

    if req.request_type == "new_brand" and payload.get("brand_name"):
        created_brand = brand_service.create_brand(
            db,
            actor_user_id=admin_user_id,
            payload=BrandCreateRequest(
                name=str(payload["brand_name"]),
                official_website_url=payload.get("website_url"),
                status="approved",
                verification_status="verified",
            ),
        )
        resolved_id = created_brand.id
        # Re-bind tenant context after inner commit
        req = _admin_bind_review_request_org(db, admin_user_id=admin_user_id, request_id=request_id)
    elif req.request_type == "new_data_source" and payload.get("canonical_url"):
        created_src = create_data_source(
            db,
            actor_user_id=admin_user_id,
            payload=DataSourceCreateRequest(
                source_name=str(
                    payload.get("source_name") or payload.get("domain") or "Approved Source"
                ),
                source_type=payload.get("source_type", "official_website"),
                canonical_url=str(payload["canonical_url"]),
                lifecycle_status="approved",
                verification_status="verified",
                collection_method="not_configured",
            ),
        )
        resolved_id = created_src.id
        req = _admin_bind_review_request_org(db, admin_user_id=admin_user_id, request_id=request_id)

    now = datetime.now(UTC)
    req.status = "approved"
    req.reviewed_by_user_id = admin_user_id
    req.reviewer_notes = reviewer_notes.strip()
    req.resolved_resource_id = resolved_id
    req.reviewed_at = now
    req.updated_at = now

    record_audit_event(
        db,
        action="review_request.approved",
        resource_type="review_request",
        actor_user_id=admin_user_id,
        organization_id=req.organization_id,
        resource_id=req.id,
        metadata={"request_type": req.request_type, "resolved_resource_id": str(resolved_id)},
    )
    db.commit()
    return ReviewRequestResponse.model_validate(req)


def admin_reject_review_request(
    db: Session, *, admin_user_id: uuid.UUID, request_id: uuid.UUID, reviewer_notes: str
) -> ReviewRequestResponse:
    req = _admin_bind_review_request_org(db, admin_user_id=admin_user_id, request_id=request_id)
    if req.status not in ("pending", "under_review"):
        raise BadRequestException("Review request is already finalized.")

    now = datetime.now(UTC)
    req.status = "rejected"
    req.reviewed_by_user_id = admin_user_id
    req.reviewer_notes = reviewer_notes.strip()
    req.reviewed_at = now
    req.updated_at = now

    record_audit_event(
        db,
        action="review_request.rejected",
        resource_type="review_request",
        actor_user_id=admin_user_id,
        organization_id=req.organization_id,
        resource_id=req.id,
        metadata={"request_type": req.request_type},
    )
    db.commit()
    return ReviewRequestResponse.model_validate(req)
