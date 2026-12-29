"""Milestone 04 Data Collection Orchestrator, Governance Enforcement, History & Analytics."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
from redis import Redis
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.adapters import get_adapter_for_source_type
from app.adapters.base import check_robots_allowed
from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.db.tenant_context import set_tenant_context
from app.models.brand import Brand
from app.models.business_profile import OrganizationMarket
from app.models.competitor import Competitor
from app.models.data_collection import (
    ChangeIntelligenceRecord,
    CollectionJob,
    DetectedChange,
    NormalizedProduct,
    PriceSnapshot,
    ProductSnapshot,
    ProductVariant,
    RawObservation,
)
from app.models.data_source import DataSource, ReviewRequest, SourcePolicy, SourceSubscription
from app.schemas.data_collection import (
    CollectionJobCreateRequest,
    CollectionJobResponse,
    CollectionSourceRegisterRequest,
    CollectionSourceUpdateRequest,
    DetectedChangeResponse,
    NormalizedProductResponse,
    PriceSnapshotResponse,
)
from app.services import source_service
from app.services.audit_service import record_audit_event
from app.services.change_detection_service import (
    confirm_missing_products,
    persist_observation_and_detect_changes,
)
from app.services.collection_intelligence_service import enrich_detected_changes_with_gemini
from app.services.gemini_service import GeminiService
from app.services.website_retrieval_service import WebsiteRetrievalError
from app.utils.url_normalization import normalize_website_url

logger = logging.getLogger(__name__)

COLLECTION_QUEUE_KEY = "signalintel:collection:queue"
COLLECTION_PROCESSING_KEY = "signalintel:collection:processing"

COLLECTION_STAGE_PROGRESS = {
    "validating_governance": 10,
    "discovering_resources": 25,
    "collecting_resources": 55,
    "normalizing_and_detecting": 75,
    "enriching_intelligence": 90,
    "finalizing": 100,
}


def enqueue_collection_job(
    settings: Settings, job_id: uuid.UUID, organization_id: uuid.UUID
) -> bool:
    """Push durable collection job envelope onto Redis reliable queue."""
    try:
        client = Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2)
        payload = json.dumps({"job_id": str(job_id), "organization_id": str(organization_id)})
        client.lpush(COLLECTION_QUEUE_KEY, payload)
        client.close()
        return True
    except Exception as exc:
        logger.warning("Failed to enqueue collection job %s: %s", job_id, type(exc).__name__)
        return False


def _competitor_display_name(db: Session, comp: Competitor | None) -> str | None:
    if comp is None:
        return None
    if comp.brand_id:
        brand = db.execute(select(Brand).where(Brand.id == comp.brand_id)).scalar_one_or_none()
        if brand:
            return brand.name
    return comp.custom_brand_name or "Unnamed Competitor"


def _latest_policy(db: Session, data_source_id: uuid.UUID) -> SourcePolicy | None:
    return db.execute(
        select(SourcePolicy)
        .where(SourcePolicy.data_source_id == data_source_id)
        .order_by(SourcePolicy.policy_version.desc())
        .limit(1)
    ).scalar_one_or_none()


def _verify_collection_governance(
    db: Session,
    *,
    organization_id: uuid.UUID,
    competitor_id: uuid.UUID,
    source_id: uuid.UUID,
) -> tuple[Competitor, DataSource, SourceSubscription]:
    """Enforce Milestone 03 source governance & tenant ownership before every collection (M04.05)."""
    comp = db.execute(
        select(Competitor).where(
            Competitor.id == competitor_id,
            Competitor.organization_id == organization_id,
        )
    ).scalar_one_or_none()
    if comp is None:
        raise NotFoundException("Competitor not found in this workspace.")
    if comp.tracking_status in ("archived", "paused"):
        raise BadRequestException(
            f"Cannot collect data for a competitor with status '{comp.tracking_status}'."
        )

    sub = db.execute(
        select(SourceSubscription).where(
            SourceSubscription.organization_id == organization_id,
            SourceSubscription.competitor_id == competitor_id,
            SourceSubscription.data_source_id == source_id,
        )
    ).scalar_one_or_none()
    if sub is None:
        raise BadRequestException(
            "This data source is not linked to the specified competitor in your workspace."
        )
    if not sub.is_enabled or sub.configuration_status in ("paused", "revoked"):
        raise BadRequestException("This source subscription is paused or revoked.")

    source = db.execute(select(DataSource).where(DataSource.id == source_id)).scalar_one_or_none()
    if source is None:
        raise NotFoundException("Data source not found.")

    policy = _latest_policy(db, source.id)
    eligibility = source_service.evaluate_source_eligibility(source=source, policy=policy)
    if not eligibility.eligible:
        raise BadRequestException(
            f"Source governance blocked collection ({eligibility.reason_code}): "
            f"{eligibility.reason_message}"
        )

    return comp, source, sub


# --- Source Registration & Management APIs (M04.43) ---


def list_collection_sources(
    db: Session, *, tenant: TenantContext, competitor_id: uuid.UUID | None = None
) -> list[dict[str, Any]]:
    stmt = select(SourceSubscription).where(
        SourceSubscription.organization_id == tenant.organization_id
    )
    if competitor_id is not None:
        stmt = stmt.where(SourceSubscription.competitor_id == competitor_id)
    subs = db.execute(stmt.order_by(SourceSubscription.created_at.desc())).scalars().all()

    results: list[dict[str, Any]] = []
    for sub in subs:
        src = db.execute(
            select(DataSource).where(DataSource.id == sub.data_source_id)
        ).scalar_one_or_none()
        if src is None:
            continue
        comp = (
            db.execute(
                select(Competitor).where(Competitor.id == sub.competitor_id)
            ).scalar_one_or_none()
            if sub.competitor_id
            else None
        )
        policy = _latest_policy(db, src.id)
        elig = source_service.evaluate_source_eligibility(source=src, policy=policy)

        last_ok = db.execute(
            select(CollectionJob.completed_at)
            .where(
                CollectionJob.organization_id == tenant.organization_id,
                CollectionJob.source_id == src.id,
                CollectionJob.status.in_(("completed", "completed_with_warnings")),
            )
            .order_by(CollectionJob.completed_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        last_fail = db.execute(
            select(CollectionJob.completed_at)
            .where(
                CollectionJob.organization_id == tenant.organization_id,
                CollectionJob.source_id == src.id,
                CollectionJob.status == "failed",
            )
            .order_by(CollectionJob.completed_at.desc())
            .limit(1)
        ).scalar_one_or_none()

        next_scheduled = None
        if sub.is_enabled and elig.eligible and sub.desired_frequency in ("daily", "weekly"):
            base_dt = last_ok or sub.created_at
            delta = timedelta(days=1 if sub.desired_frequency == "daily" else 7)
            next_scheduled = (base_dt + delta).isoformat()

        results.append(
            {
                "id": str(sub.id),
                "source_id": str(src.id),
                "competitor_id": str(sub.competitor_id) if sub.competitor_id else None,
                "competitor_name": _competitor_display_name(db, comp),
                "source_name": src.source_name,
                "source_url": src.canonical_url,
                "domain": src.domain,
                "source_type": src.source_type,
                "collection_method": src.collection_method,
                "approval_status": src.lifecycle_status,
                "policy_status": policy.access_policy_status if policy else "unknown",
                "eligible": elig.eligible,
                "ineligibility_reason": None if elig.eligible else elig.reason_message,
                "is_enabled": sub.is_enabled,
                "configuration_status": sub.configuration_status,
                "desired_frequency": sub.desired_frequency,
                "last_collected_at": last_ok.isoformat() if last_ok else None,
                "last_failed_at": last_fail.isoformat() if last_fail else None,
                "next_scheduled_at": next_scheduled,
                "created_at": sub.created_at.isoformat(),
            }
        )
    return results


def register_collection_source(
    db: Session,
    *,
    tenant: TenantContext,
    payload: CollectionSourceRegisterRequest,
) -> dict[str, Any]:
    """Register a competitor source following existing M03 governance (never auto-approves, M04.07)."""
    comp = db.execute(
        select(Competitor).where(
            Competitor.id == payload.competitor_id,
            Competitor.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if comp is None:
        raise NotFoundException("Competitor not found in this workspace.")

    canonical_url, normalized_url, domain = normalize_website_url(payload.source_url)
    market_id = payload.organization_market_id or comp.organization_market_id

    market = db.execute(
        select(OrganizationMarket).where(
            OrganizationMarket.id == market_id,
            OrganizationMarket.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if market is None:
        raise BadRequestException("Invalid market for this workspace.")

    # Check if an approved global DataSource already exists for this normalized URL
    approved_src = db.execute(
        select(DataSource).where(
            DataSource.normalized_url == normalized_url,
            DataSource.lifecycle_status == "approved",
        )
    ).scalar_one_or_none()

    if approved_src is not None:
        existing_sub = db.execute(
            select(SourceSubscription).where(
                SourceSubscription.organization_id == tenant.organization_id,
                SourceSubscription.data_source_id == approved_src.id,
                SourceSubscription.organization_market_id == market.id,
            )
        ).scalar_one_or_none()
        if existing_sub is not None:
            raise ConflictException("This source is already registered in this market.")

        sub = SourceSubscription(
            organization_id=tenant.organization_id,
            competitor_id=comp.id,
            data_source_id=approved_src.id,
            organization_market_id=market.id,
            is_enabled=True,
            desired_frequency=payload.desired_frequency,
            configuration_status="configured",
        )
        db.add(sub)
        db.flush()
        record_audit_event(
            db,
            action="collection_source.linked",
            resource_type="source_subscription",
            actor_user_id=tenant.user.id,
            organization_id=tenant.organization_id,
            resource_id=sub.id,
            metadata={"data_source_id": str(approved_src.id), "domain": domain},
        )
        db.commit()
        return {
            "status": "linked_approved_source",
            "subscription_id": str(sub.id),
            "source_id": str(approved_src.id),
            "approval_status": approved_src.lifecycle_status,
            "message": "Approved global source linked to competitor.",
        }

    # Unknown / unapproved URL -> create governance ReviewRequest (NEVER auto-approve!)
    req = ReviewRequest(
        organization_id=tenant.organization_id,
        requested_by_user_id=tenant.user.id,
        request_type="new_data_source",
        submitted_payload_json={
            "competitor_id": str(comp.id),
            "source_name": payload.source_name.strip(),
            "source_url": canonical_url,
            "domain": domain,
            "source_type": payload.source_type,
            "desired_frequency": payload.desired_frequency,
            "organization_market_id": str(market.id),
        },
        status="pending",
    )
    db.add(req)
    db.flush()
    record_audit_event(
        db,
        action="collection_source.approval_requested",
        resource_type="review_request",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=req.id,
        metadata={"domain": domain, "source_type": payload.source_type},
    )
    db.commit()
    return {
        "status": "pending_review",
        "review_request_id": str(req.id),
        "approval_status": "pending_review",
        "message": (
            "Source submitted for governance and access-policy review. "
            "Collection will be enabled only after platform-admin approval."
        ),
    }


def update_collection_source(
    db: Session,
    *,
    tenant: TenantContext,
    subscription_id: uuid.UUID,
    payload: CollectionSourceUpdateRequest,
) -> dict[str, Any]:
    sub = db.execute(
        select(SourceSubscription).where(
            SourceSubscription.id == subscription_id,
            SourceSubscription.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if sub is None:
        raise NotFoundException("Collection source subscription not found.")

    if payload.is_enabled is not None:
        sub.is_enabled = payload.is_enabled
        sub.configuration_status = "configured" if payload.is_enabled else "paused"
    if payload.desired_frequency is not None:
        sub.desired_frequency = payload.desired_frequency
    sub.updated_at = datetime.now(UTC)

    record_audit_event(
        db,
        action="collection_source.updated",
        resource_type="source_subscription",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=sub.id,
        metadata={"is_enabled": sub.is_enabled, "desired_frequency": sub.desired_frequency},
    )
    db.commit()
    return {
        "id": str(sub.id),
        "is_enabled": sub.is_enabled,
        "configuration_status": sub.configuration_status,
        "desired_frequency": sub.desired_frequency,
    }


def revoke_collection_source(
    db: Session, *, tenant: TenantContext, subscription_id: uuid.UUID
) -> dict[str, Any]:
    sub = db.execute(
        select(SourceSubscription).where(
            SourceSubscription.id == subscription_id,
            SourceSubscription.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if sub is None:
        raise NotFoundException("Collection source subscription not found.")

    sub.is_enabled = False
    sub.configuration_status = "revoked"
    sub.updated_at = datetime.now(UTC)
    record_audit_event(
        db,
        action="collection_source.revoked",
        resource_type="source_subscription",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=sub.id,
    )
    db.commit()
    return {"id": str(sub.id), "configuration_status": "revoked", "is_enabled": False}


# --- Job Creation, Status & Cancellation (M04.44 - M04.45) ---


def _hydrate_job(db: Session, job: CollectionJob) -> CollectionJobResponse:
    comp = db.execute(
        select(Competitor).where(Competitor.id == job.competitor_id)
    ).scalar_one_or_none()
    src = db.execute(select(DataSource).where(DataSource.id == job.source_id)).scalar_one_or_none()
    return CollectionJobResponse(
        id=job.id,
        organization_id=job.organization_id,
        competitor_id=job.competitor_id,
        competitor_name=_competitor_display_name(db, comp),
        source_id=job.source_id,
        source_name=src.source_name if src else None,
        source_domain=src.domain if src else None,
        job_type=job.job_type,
        status=job.status,
        current_stage=job.current_stage,
        progress_percentage=job.progress_percentage,
        pages_discovered=job.pages_discovered,
        pages_processed=job.pages_processed,
        failed_resources=job.failed_resources,
        observations_created=job.observations_created,
        changes_detected=job.changes_detected,
        retry_count=job.retry_count,
        error_code=job.error_code,
        error_message=job.error_message,
        started_at=job.started_at,
        completed_at=job.completed_at,
        created_at=job.created_at,
    )


def create_collection_job(
    db: Session,
    *,
    organization_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    payload: CollectionJobCreateRequest,
    settings: Settings,
    enqueue: bool = True,
) -> CollectionJobResponse:
    if not settings.collection_engine_enabled:
        raise BadRequestException("Data collection engine is currently disabled.")

    _, _, sub = _verify_collection_governance(
        db,
        organization_id=organization_id,
        competitor_id=payload.competitor_id,
        source_id=payload.source_id,
    )

    active_count = int(
        db.execute(
            select(func.count(CollectionJob.id)).where(
                CollectionJob.organization_id == organization_id,
                CollectionJob.status.in_(("queued", "running")),
            )
        ).scalar_one()
        or 0
    )
    if active_count >= settings.collection_max_concurrent_jobs:
        raise ConflictException(
            f"Maximum concurrent collection jobs ({settings.collection_max_concurrent_jobs}) reached."
        )

    now = datetime.now(UTC)
    job = CollectionJob(
        organization_id=organization_id,
        competitor_id=payload.competitor_id,
        source_id=payload.source_id,
        source_subscription_id=sub.id,
        requested_by_user_id=actor_user_id,
        job_type=payload.job_type,
        status="queued",
        current_stage="validating_governance",
        progress_percentage=COLLECTION_STAGE_PROGRESS["validating_governance"],
        created_at=now,
        updated_at=now,
    )
    db.add(job)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictException(
            "A collection job is already active for this competitor and source."
        ) from exc

    record_audit_event(
        db,
        action="collection_job.queued",
        resource_type="collection_job",
        actor_user_id=actor_user_id,
        organization_id=organization_id,
        resource_id=job.id,
        metadata={"competitor_id": str(payload.competitor_id), "job_type": payload.job_type},
    )
    db.commit()

    if enqueue:
        enqueue_collection_job(settings, job.id, organization_id)

    return _hydrate_job(db, job)


def list_collection_jobs(
    db: Session,
    *,
    tenant: TenantContext,
    competitor_id: uuid.UUID | None = None,
    status_filter: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[CollectionJobResponse], int]:
    stmt = select(CollectionJob).where(CollectionJob.organization_id == tenant.organization_id)
    if competitor_id is not None:
        stmt = stmt.where(CollectionJob.competitor_id == competitor_id)
    if status_filter:
        stmt = stmt.where(CollectionJob.status == status_filter)
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one() or 0)
    rows = (
        db.execute(
            stmt.order_by(CollectionJob.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return [_hydrate_job(db, r) for r in rows], total


def get_collection_job(
    db: Session, *, tenant: TenantContext, job_id: uuid.UUID
) -> CollectionJobResponse:
    job = db.execute(
        select(CollectionJob).where(
            CollectionJob.id == job_id,
            CollectionJob.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if job is None:
        raise NotFoundException("Collection job not found.")
    return _hydrate_job(db, job)


def cancel_collection_job(
    db: Session, *, tenant: TenantContext, job_id: uuid.UUID
) -> CollectionJobResponse:
    job = db.execute(
        select(CollectionJob).where(
            CollectionJob.id == job_id,
            CollectionJob.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if job is None:
        raise NotFoundException("Collection job not found.")
    if job.status not in ("queued", "running"):
        raise BadRequestException(f"Cannot cancel a collection job in '{job.status}' status.")

    now = datetime.now(UTC)
    job.status = "cancelled"
    job.completed_at = now
    job.updated_at = now
    record_audit_event(
        db,
        action="collection_job.cancelled",
        resource_type="collection_job",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=job.id,
    )
    db.commit()
    return _hydrate_job(db, job)


# --- Worker Pipeline Executor (M04.39 - M04.42) ---


def _commit_with_rls(db: Session, org_id: uuid.UUID, user_id: uuid.UUID | None) -> None:
    """Commit the current transaction and re-bind transaction-local PostgreSQL RLS context."""
    db.commit()
    set_tenant_context(db, organization_id=org_id, user_id=user_id)


def _advance_collection_stage(db: Session, job: CollectionJob, stage: str) -> bool:
    db.refresh(job)
    if job.status == "cancelled":
        return False
    job.current_stage = stage
    job.progress_percentage = COLLECTION_STAGE_PROGRESS.get(stage, job.progress_percentage)
    job.updated_at = datetime.now(UTC)
    _commit_with_rls(db, job.organization_id, job.requested_by_user_id)
    return True


def execute_collection_job(
    db: Session,
    *,
    job_id: uuid.UUID,
    settings: Settings,
    http_client: httpx.Client | None = None,
    gemini: GeminiService | None = None,
    skip_ssrf_dns: bool = False,
) -> CollectionJob:
    """Execute an authorized collection job end-to-end inside a background worker."""
    job = db.execute(select(CollectionJob).where(CollectionJob.id == job_id)).scalar_one_or_none()
    if job is None:
        raise NotFoundException("Collection job not found.")
    if job.status in ("completed", "completed_with_warnings", "cancelled"):
        return job

    now = datetime.now(UTC)
    job.status = "running"
    job.started_at = job.started_at or now
    job.updated_at = now
    record_audit_event(
        db,
        action="collection_job.started",
        resource_type="collection_job",
        actor_user_id=job.requested_by_user_id,
        organization_id=job.organization_id,
        resource_id=job.id,
    )
    _commit_with_rls(db, job.organization_id, job.requested_by_user_id)

    try:
        # Stage 1: Re-verify source governance right before retrieval
        _, source, _ = _verify_collection_governance(
            db,
            organization_id=job.organization_id,
            competitor_id=job.competitor_id,
            source_id=job.source_id,
        )

        adapter = get_adapter_for_source_type(source.source_type)

        # Stage 2: Resource discovery
        if not _advance_collection_stage(db, job, "discovering_resources"):
            return job

        max_pages = min(settings.collection_max_pages_per_source, 25)
        resources = adapter.discover_resources(
            source.canonical_url,
            settings,
            http_client=http_client,
            max_pages=max_pages,
            skip_ssrf_dns=skip_ssrf_dns,
        )
        job.pages_discovered = len(resources)
        _commit_with_rls(db, job.organization_id, job.requested_by_user_id)

        # Stage 3 & 4: Conditional HTTP retrieval, extraction, normalization & change detection
        if not _advance_collection_stage(db, job, "collecting_resources"):
            return job

        all_changes: list[DetectedChange] = []
        seen_product_ids: set[uuid.UUID] = set()
        successful_pages = 0

        for res in resources:
            db.refresh(job)
            if job.status == "cancelled":
                return job

            if not check_robots_allowed(
                source.canonical_url,
                res.url,
                settings,
                http_client=http_client,
                skip_ssrf_dns=skip_ssrf_dns,
            ):
                job.failed_resources += 1
                _commit_with_rls(db, job.organization_id, job.requested_by_user_id)
                continue

            # Look up last ETag / Last-Modified for conditional HTTP GET
            last_obs = (
                db.execute(
                    select(RawObservation)
                    .where(
                        RawObservation.organization_id == job.organization_id,
                        RawObservation.source_id == source.id,
                        RawObservation.resource_url == res.url,
                        RawObservation.extraction_status == "succeeded",
                    )
                    .order_by(RawObservation.retrieved_at.desc())
                    .limit(1)
                )
                .scalars()
                .first()
            )
            try:
                fetched = adapter.fetch_resource(
                    res,
                    settings,
                    http_client=http_client,
                    etag=last_obs.etag if last_obs else None,
                    last_modified=last_obs.last_modified if last_obs else None,
                    skip_ssrf_dns=skip_ssrf_dns,
                )
                obs_out = adapter.extract_content(res, fetched)
                _, changes, prod_ids = persist_observation_and_detect_changes(
                    db,
                    organization_id=job.organization_id,
                    competitor_id=job.competitor_id,
                    source_id=source.id,
                    collection_job_id=job.id,
                    observation_output=obs_out,
                    settings=settings,
                )
                all_changes.extend(changes)
                seen_product_ids.update(prod_ids)
                successful_pages += 1
                job.pages_processed += 1
                job.observations_created += 1
                job.changes_detected += len(changes)
                _commit_with_rls(db, job.organization_id, job.requested_by_user_id)
            except WebsiteRetrievalError as exc:
                job.failed_resources += 1
                job.pages_processed += 1
                _commit_with_rls(db, job.organization_id, job.requested_by_user_id)
                logger.info("Resource %s skipped (%s)", res.url, exc.code)
                continue

        # Stage 4b: Confirm product removals ONLY if collection succeeded on at least 1 page
        if not _advance_collection_stage(db, job, "normalizing_and_detecting"):
            return job
        if successful_pages > 0:
            removed = confirm_missing_products(
                db,
                organization_id=job.organization_id,
                competitor_id=job.competitor_id,
                source_id=source.id,
                collection_job_id=job.id,
                seen_product_ids=seen_product_ids,
                settings=settings,
            )
            all_changes.extend(removed)
            job.changes_detected += len(removed)
            _commit_with_rls(db, job.organization_id, job.requested_by_user_id)

        # Stage 5: Gemini intelligence enrichment ONLY for newly detected changes
        if not _advance_collection_stage(db, job, "enriching_intelligence"):
            return job
        if all_changes:
            enrich_detected_changes_with_gemini(
                db, changes=all_changes, settings=settings, gemini=gemini
            )
            _commit_with_rls(db, job.organization_id, job.requested_by_user_id)

        # Stage 6: Finalize
        job.current_stage = "finalizing"
        job.progress_percentage = 100
        job.completed_at = datetime.now(UTC)
        job.updated_at = job.completed_at
        if successful_pages == 0 and job.failed_resources > 0:
            job.status = "failed"
            job.error_code = "all_resources_failed"
            job.error_message = "No resources could be retrieved from this source."
        elif job.failed_resources > 0:
            job.status = "completed_with_warnings"
        else:
            job.status = "completed"

        record_audit_event(
            db,
            action=f"collection_job.{job.status}",
            resource_type="collection_job",
            actor_user_id=job.requested_by_user_id,
            organization_id=job.organization_id,
            resource_id=job.id,
            metadata={
                "observations_created": job.observations_created,
                "changes_detected": job.changes_detected,
                "failed_resources": job.failed_resources,
            },
        )
        db.commit()
        return job

    except (BadRequestException, NotFoundException) as exc:
        db.rollback()
        failed = db.execute(
            select(CollectionJob).where(CollectionJob.id == job_id)
        ).scalar_one_or_none()
        if failed is not None:
            failed.status = "failed"
            failed.error_code = getattr(exc, "code", "governance_or_config_error")
            failed.error_message = getattr(exc, "message", str(exc))[:500]
            failed.completed_at = datetime.now(UTC)
            failed.updated_at = failed.completed_at
            db.commit()
            return failed
        raise
    except Exception as exc:
        logger.exception("Unexpected error in collection job %s: %s", job_id, type(exc).__name__)
        db.rollback()
        failed = db.execute(
            select(CollectionJob).where(CollectionJob.id == job_id)
        ).scalar_one_or_none()
        if failed is not None:
            failed.status = "failed"
            failed.error_code = "internal_collection_error"
            failed.error_message = "An unexpected error occurred during data collection."
            failed.completed_at = datetime.now(UTC)
            failed.updated_at = failed.completed_at
            db.commit()
            return failed
        raise


# --- Product, Price History, Change Feed & Analytics Queries (M04.46 - M04.49) ---


def _is_product_stale(last_observed: datetime, frequency: str = "daily") -> bool:
    obs_utc = last_observed if last_observed.tzinfo else last_observed.replace(tzinfo=UTC)
    max_age = timedelta(days=2 if frequency == "daily" else 10)
    return (datetime.now(UTC) - obs_utc) > max_age


def _hydrate_product(db: Session, prod: NormalizedProduct) -> NormalizedProductResponse:
    comp = db.execute(
        select(Competitor).where(Competitor.id == prod.competitor_id)
    ).scalar_one_or_none()
    recent_prices = (
        db.execute(
            select(PriceSnapshot.current_price)
            .where(
                PriceSnapshot.organization_id == prod.organization_id,
                PriceSnapshot.product_id == prod.id,
                PriceSnapshot.current_price.is_not(None),
            )
            .order_by(PriceSnapshot.observed_at.desc())
            .limit(2)
        )
        .scalars()
        .all()
    )
    prev_price = recent_prices[1] if len(recent_prices) >= 2 else None
    return NormalizedProductResponse(
        id=prod.id,
        competitor_id=prod.competitor_id,
        competitor_name=_competitor_display_name(db, comp),
        source_id=prod.source_id,
        entity_type=prod.entity_type,
        product_name=prod.product_name,
        product_url=prod.product_url,
        product_category=prod.product_category,
        brand_name=prod.brand_name,
        description=prod.description,
        sku=prod.sku,
        image_url=prod.image_url,
        availability_status=prod.availability_status,
        current_price=prod.current_price,
        previous_price=prev_price,
        original_price=prod.original_price,
        currency=prod.currency,
        is_on_sale=prod.is_on_sale,
        promo_text=prod.promo_text,
        is_removed=prod.is_removed,
        data_quality_status=prod.data_quality_status,
        is_stale=_is_product_stale(prod.last_observed_at),
        first_observed_at=prod.first_observed_at,
        last_observed_at=prod.last_observed_at,
    )


def list_competitor_products(
    db: Session,
    *,
    tenant: TenantContext,
    competitor_id: uuid.UUID | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[NormalizedProductResponse], int]:
    stmt = select(NormalizedProduct).where(
        NormalizedProduct.organization_id == tenant.organization_id
    )
    if competitor_id is not None:
        stmt = stmt.where(NormalizedProduct.competitor_id == competitor_id)
    if search:
        pat = f"%{search.strip().lower()}%"
        stmt = stmt.where(NormalizedProduct.normalized_product_name.like(pat))

    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one() or 0)
    rows = (
        db.execute(
            stmt.order_by(NormalizedProduct.last_observed_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return [_hydrate_product(db, r) for r in rows], total


def get_product_detail(
    db: Session, *, tenant: TenantContext, product_id: uuid.UUID
) -> dict[str, Any]:
    prod = db.execute(
        select(NormalizedProduct).where(
            NormalizedProduct.id == product_id,
            NormalizedProduct.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if prod is None:
        raise NotFoundException("Product not found.")
    variants = (
        db.execute(
            select(ProductVariant).where(
                ProductVariant.organization_id == tenant.organization_id,
                ProductVariant.product_id == prod.id,
            )
        )
        .scalars()
        .all()
    )
    return {
        "product": _hydrate_product(db, prod).model_dump(mode="json"),
        "variants": [
            {
                "id": str(v.id),
                "variant_name": v.variant_name,
                "sku": v.sku,
                "current_price": str(v.current_price) if v.current_price is not None else None,
                "currency": v.currency,
                "availability_status": v.availability_status,
                "attributes": v.attributes_json,
            }
            for v in variants
        ],
    }


def get_product_history(
    db: Session, *, tenant: TenantContext, product_id: uuid.UUID
) -> list[dict[str, Any]]:
    prod = db.execute(
        select(NormalizedProduct).where(
            NormalizedProduct.id == product_id,
            NormalizedProduct.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if prod is None:
        raise NotFoundException("Product not found.")
    snaps = (
        db.execute(
            select(ProductSnapshot)
            .where(
                ProductSnapshot.organization_id == tenant.organization_id,
                ProductSnapshot.product_id == prod.id,
            )
            .order_by(ProductSnapshot.observed_at.desc())
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(s.id),
            "observation_id": str(s.observation_id),
            "product_name": s.product_name,
            "product_category": s.product_category,
            "availability_status": s.availability_status,
            "promo_text": s.promo_text,
            "content_hash": s.content_hash,
            "observed_at": s.observed_at.isoformat(),
        }
        for s in snaps
    ]


def get_product_price_history(
    db: Session,
    *,
    tenant: TenantContext,
    product_id: uuid.UUID,
    currency: str | None = None,
    variant_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    prod = db.execute(
        select(NormalizedProduct).where(
            NormalizedProduct.id == product_id,
            NormalizedProduct.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if prod is None:
        raise NotFoundException("Product not found.")

    stmt = select(PriceSnapshot).where(
        PriceSnapshot.organization_id == tenant.organization_id,
        PriceSnapshot.product_id == prod.id,
    )
    if currency:
        stmt = stmt.where(PriceSnapshot.currency == currency.upper())
    if variant_id:
        stmt = stmt.where(PriceSnapshot.variant_id == variant_id)

    snaps = db.execute(stmt.order_by(PriceSnapshot.observed_at.asc())).scalars().all()

    # Keep currencies strictly separated (never mix currencies in min/max calculations)
    currencies = sorted({s.currency for s in snaps})
    active_currency = (
        currency.upper() if currency else (currencies[0] if currencies else prod.currency)
    )
    filtered = [s for s in snaps if s.currency == active_currency] if active_currency else snaps
    prices = [s.current_price for s in filtered if s.current_price is not None]

    latest = prices[-1] if prices else None
    previous = prices[-2] if len(prices) >= 2 else None
    lowest = min(prices) if prices else None
    highest = max(prices) if prices else None
    pct_change = None
    if latest is not None and previous is not None and previous > Decimal("0"):
        pct_change = str(
            (((latest - previous) / previous) * Decimal("100")).quantize(Decimal("0.01"))
        )

    return {
        "product_id": str(prod.id),
        "currency": active_currency,
        "available_currencies": currencies,
        "coverage_note": ("SignalIntel observed prices over the recorded observation period only."),
        "summary": {
            "latest_observed_price": str(latest) if latest is not None else None,
            "previous_observed_price": str(previous) if previous is not None else None,
            "lowest_observed_price": str(lowest) if lowest is not None else None,
            "highest_observed_price": str(highest) if highest is not None else None,
            "latest_change_percentage": pct_change,
            "observation_count": len(filtered),
        },
        "snapshots": [
            PriceSnapshotResponse.model_validate(s).model_dump(mode="json") for s in filtered
        ],
    }


def _hydrate_change(db: Session, ch: DetectedChange) -> DetectedChangeResponse:
    comp = db.execute(
        select(Competitor).where(Competitor.id == ch.competitor_id)
    ).scalar_one_or_none()
    prod = (
        db.execute(
            select(NormalizedProduct).where(NormalizedProduct.id == ch.product_id)
        ).scalar_one_or_none()
        if ch.product_id
        else None
    )
    intel = db.execute(
        select(ChangeIntelligenceRecord).where(ChangeIntelligenceRecord.detected_change_id == ch.id)
    ).scalar_one_or_none()

    return DetectedChangeResponse(
        id=ch.id,
        competitor_id=ch.competitor_id,
        competitor_name=_competitor_display_name(db, comp),
        source_id=ch.source_id,
        collection_job_id=ch.collection_job_id,
        product_id=ch.product_id,
        product_name=prod.product_name if prod else None,
        event_type=ch.event_type,
        resource_url=ch.resource_url,
        previous_value=ch.previous_value_json or {},
        current_value=ch.current_value_json or {},
        change_summary=ch.change_summary,
        observed_at=ch.observed_at,
        detected_at=ch.detected_at,
        previous_observation_id=ch.previous_observation_id,
        current_observation_id=ch.current_observation_id,
        verification_status=ch.verification_status,
        intelligence=(
            {
                "business_interpretation": intel.business_interpretation,
                "potential_market_implication": intel.potential_market_implication,
                "supporting_observation_ids": intel.supporting_observation_ids_json,
                "limitations": intel.limitations_json,
                "requires_human_review": intel.requires_human_review,
                "model_name": intel.model_name,
            }
            if intel
            else None
        ),
    )


def list_detected_changes(
    db: Session,
    *,
    tenant: TenantContext,
    competitor_id: uuid.UUID | None = None,
    event_type: str | None = None,
    product_id: uuid.UUID | None = None,
    verification_status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[DetectedChangeResponse], int]:
    stmt = select(DetectedChange).where(DetectedChange.organization_id == tenant.organization_id)
    if competitor_id is not None:
        stmt = stmt.where(DetectedChange.competitor_id == competitor_id)
    if event_type:
        stmt = stmt.where(DetectedChange.event_type == event_type)
    if product_id is not None:
        stmt = stmt.where(DetectedChange.product_id == product_id)
    if verification_status:
        stmt = stmt.where(DetectedChange.verification_status == verification_status)

    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one() or 0)
    rows = (
        db.execute(
            stmt.order_by(DetectedChange.observed_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return [_hydrate_change(db, r) for r in rows], total


def get_detected_change(
    db: Session, *, tenant: TenantContext, change_id: uuid.UUID
) -> DetectedChangeResponse:
    ch = db.execute(
        select(DetectedChange).where(
            DetectedChange.id == change_id,
            DetectedChange.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if ch is None:
        raise NotFoundException("Detected change not found.")
    return _hydrate_change(db, ch)


def get_collection_analytics_overview(
    db: Session, *, tenant: TenantContext, competitor_id: uuid.UUID | None = None
) -> dict[str, Any]:
    org_id = tenant.organization_id

    sub_q = select(func.count(SourceSubscription.id)).where(
        SourceSubscription.organization_id == org_id,
        SourceSubscription.is_enabled.is_(True),
    )
    job_ok_q = select(func.count(CollectionJob.id)).where(
        CollectionJob.organization_id == org_id,
        CollectionJob.status.in_(("completed", "completed_with_warnings")),
    )
    job_fail_q = select(func.count(CollectionJob.id)).where(
        CollectionJob.organization_id == org_id,
        CollectionJob.status == "failed",
    )
    prod_q = select(func.count(NormalizedProduct.id)).where(
        NormalizedProduct.organization_id == org_id,
        NormalizedProduct.is_removed.is_(False),
    )
    change_q = select(func.count(DetectedChange.id)).where(DetectedChange.organization_id == org_id)
    price_change_q = select(func.count(DetectedChange.id)).where(
        DetectedChange.organization_id == org_id,
        DetectedChange.event_type.in_(("price_increased", "price_decreased")),
    )
    launch_q = select(func.count(DetectedChange.id)).where(
        DetectedChange.organization_id == org_id,
        DetectedChange.event_type == "product_discovered",
    )
    last_job_q = select(func.max(CollectionJob.completed_at)).where(
        CollectionJob.organization_id == org_id,
        CollectionJob.status.in_(("completed", "completed_with_warnings")),
    )

    if competitor_id is not None:
        sub_q = sub_q.where(SourceSubscription.competitor_id == competitor_id)
        job_ok_q = job_ok_q.where(CollectionJob.competitor_id == competitor_id)
        job_fail_q = job_fail_q.where(CollectionJob.competitor_id == competitor_id)
        prod_q = prod_q.where(NormalizedProduct.competitor_id == competitor_id)
        change_q = change_q.where(DetectedChange.competitor_id == competitor_id)
        price_change_q = price_change_q.where(DetectedChange.competitor_id == competitor_id)
        launch_q = launch_q.where(DetectedChange.competitor_id == competitor_id)
        last_job_q = last_job_q.where(CollectionJob.competitor_id == competitor_id)

    ok_cnt = int(db.execute(job_ok_q).scalar_one() or 0)
    fail_cnt = int(db.execute(job_fail_q).scalar_one() or 0)
    total_finished = ok_cnt + fail_cnt
    success_rate = round((ok_cnt / total_finished) * 100, 1) if total_finished > 0 else None
    last_ts = db.execute(last_job_q).scalar_one_or_none()

    # Data quality counts from real normalized products
    quality_rows = db.execute(
        select(NormalizedProduct.data_quality_status, func.count(NormalizedProduct.id))
        .where(
            NormalizedProduct.organization_id == org_id,
            *(
                [NormalizedProduct.competitor_id == competitor_id]
                if competitor_id is not None
                else []
            ),
        )
        .group_by(NormalizedProduct.data_quality_status)
    ).all()
    quality_summary = {status: int(cnt) for status, cnt in quality_rows}

    return {
        "total_active_sources": int(db.execute(sub_q).scalar_one() or 0),
        "total_successful_collections": ok_cnt,
        "failed_collections": fail_cnt,
        "collection_success_rate": success_rate,
        "products_discovered": int(db.execute(prod_q).scalar_one() or 0),
        "price_changes": int(db.execute(price_change_q).scalar_one() or 0),
        "product_launches": int(db.execute(launch_q).scalar_one() or 0),
        "detected_changes": int(db.execute(change_q).scalar_one() or 0),
        "last_collection_at": last_ts.isoformat() if last_ts else None,
        "data_quality_summary": quality_summary,
    }
