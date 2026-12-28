"""AI-Powered Automatic Competitor Discovery Engine & Deterministic Relevance Scorer."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from redis import Redis
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.core.permissions import Permission, has_permission
from app.models.brand import Brand, BrandAlias, BrandDomain
from app.models.business_profile import BusinessProfile, OrganizationBrand, OrganizationMarket
from app.models.competitor import Competitor
from app.models.competitor_discovery import (
    BusinessWebsiteAnalysis,
    CompetitorDiscoveryCandidate,
    CompetitorDiscoveryEvidence,
    CompetitorDiscoveryJob,
)
from app.models.membership import OrganizationMember
from app.models.user import User
from app.schemas.competitor_discovery import (
    BatchRelevanceEvaluationOutput,
    CandidateRelevanceEvaluation,
    CompetitorDiscoveryDetailsResponse,
    CompetitorResearchOutput,
    DiscoveryAvailabilityResponse,
    DiscoveryCandidateResponse,
    DiscoveryEvidenceResponse,
    DiscoveryJobAcceptedResponse,
    DiscoveryJobCreateRequest,
    DiscoveryJobResultsResponse,
    DiscoveryJobStatusResponse,
    SearchPlanOutput,
)
from app.services.audit_service import record_audit_event
from app.services.brand_service import normalize_brand_name
from app.services.business_analysis_service import (
    ResolvedBusinessConfig,
    get_or_create_business_analysis,
    resolve_business_config,
)
from app.services.competitor_service import get_workspace_competitor_capacity
from app.services.discovery_prompts import (
    COMPETITOR_RESEARCH_SYSTEM_PROMPT,
    PROMPT_VERSION,
    RELEVANCE_EVALUATION_SYSTEM_PROMPT,
    SEARCH_PLAN_SYSTEM_PROMPT,
    wrap_untrusted_content,
)
from app.services.gemini_service import GeminiService, GeminiServiceError
from app.utils.url_normalization import SHARED_MARKETPLACE_DOMAINS, normalize_website_url

logger = logging.getLogger(__name__)

DISCOVERY_QUEUE_KEY = "signalintel:discovery:queue"
DISCOVERY_PROCESSING_KEY = "signalintel:discovery:processing"
DISCOVERY_METADATA_VERSION = "1.0"

COMPETITOR_TYPE_PRIORITY = {
    "direct": 5,
    "emerging": 4,
    "indirect": 3,
    "substitute": 2,
    "aspirational": 1,
}

DIMENSION_MAX_POINTS = {
    "product_similarity": 30,
    "market_overlap": 25,
    "audience_similarity": 15,
    "price_similarity": 10,
    "business_model_similarity": 10,
    "niche_similarity": 10,
}

STAGE_PROGRESS = {
    "validating_configuration": 5,
    "analyzing_website": 15,
    "understanding_business": 25,
    "researching_market": 40,
    "discovering_competitors": 55,
    "validating_candidates": 68,
    "calculating_relevance": 80,
    "filtering_duplicates": 88,
    "adding_competitors": 95,
    "finalizing_results": 100,
}


# --- Deterministic Scoring & Quality Gate (M03E.23 - M03E.26) ---


def compute_deterministic_relevance_score(
    evaluation: CandidateRelevanceEvaluation,
) -> tuple[int, dict[str, Any]]:
    """Validate every dimension against its allowed range and sum deterministically (0-100)."""
    breakdown: dict[str, Any] = {}
    total = 0
    for dim_name, max_pts in DIMENSION_MAX_POINTS.items():
        dim_obj = getattr(evaluation, dim_name)
        pts = int(dim_obj.points)
        if pts < 0 or pts > max_pts:
            raise ValueError(
                f"Dimension '{dim_name}' score {pts} exceeds allowed range 0..{max_pts}."
            )
        total += pts
        breakdown[dim_name] = {
            "points": pts,
            "max_points": max_pts,
            "explanation": dim_obj.explanation.strip(),
            "evidence_ids": list(dim_obj.evidence_ids),
            "missing_information": dim_obj.missing_information,
        }
    return total, breakdown


def classify_relevance_score(score: int) -> str:
    """Map numeric relevance score to heuristic classification."""
    if score >= 85:
        return "highly_relevant"
    if score >= 75:
        return "strong_competitor"
    if score >= 60:
        return "potential_competitor"
    return "low_relevance"


def passes_evidence_quality_gate(
    *,
    brand_name: str,
    official_website_url: str | None,
    normalized_domain: str | None,
    evidence_count: int,
    market_overlap_points: int,
    product_similarity_points: int,
    relevance_score: int,
    min_relevance_score: int,
) -> tuple[bool, str | None]:
    """Enforce evidence quality gate regardless of AI score (M03E.25)."""
    if not brand_name or len(brand_name.strip()) < 2:
        return False, "Missing valid brand identity."
    if not official_website_url or not normalized_domain:
        return False, "Missing supported official website URL."
    if normalized_domain in SHARED_MARKETPLACE_DOMAINS:
        return False, "Shared marketplace domain cannot serve as a unique brand identity."
    if evidence_count < 1:
        return False, "Insufficient supporting grounding or retrieval evidence."
    if market_overlap_points <= 0:
        return False, "Insufficient evidence of target market overlap."
    if product_similarity_points <= 0:
        return False, "Insufficient evidence of product or service overlap."
    if relevance_score < min_relevance_score:
        return (
            False,
            f"Relevance score ({relevance_score}) is below threshold ({min_relevance_score}).",
        )
    return True, None


def rank_eligible_candidates(
    candidates: list[CompetitorDiscoveryCandidate],
    evidence_counts: dict[uuid.UUID, int],
) -> list[CompetitorDiscoveryCandidate]:
    """Deterministic ranking: relevance_score DESC, type priority DESC, evidence DESC, name ASC."""
    return sorted(
        candidates,
        key=lambda c: (
            -(c.relevance_score or 0),
            -COMPETITOR_TYPE_PRIORITY.get(c.competitor_type, 0),
            -evidence_counts.get(c.id, 0),
            c.brand_name.lower(),
            str(c.id),
        ),
    )


# --- Enqueue Helper ---


def enqueue_discovery_job(
    settings: Settings, job_id: uuid.UUID, organization_id: uuid.UUID
) -> bool:
    """Push durable job envelope onto Redis list for the discovery worker."""
    try:
        client = Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2)
        payload = json.dumps({"job_id": str(job_id), "organization_id": str(organization_id)})
        client.lpush(DISCOVERY_QUEUE_KEY, payload)
        client.close()
        return True
    except Exception as exc:
        logger.warning(
            "Failed to enqueue discovery job %s to Redis: %s", job_id, type(exc).__name__
        )
        return False


# --- Availability & Job Management APIs (M03E.35 - M03E.41) ---


def get_discovery_availability(
    db: Session, *, tenant: TenantContext, settings: Settings
) -> DiscoveryAvailabilityResponse:
    cap = get_workspace_competitor_capacity(
        db, organization_id=tenant.organization_id, settings=settings
    )
    blocking: list[str] = []

    if not settings.competitor_discovery_enabled:
        blocking.append("AI competitor discovery is currently disabled by server configuration.")
    if not settings.gemini_api_key.strip():
        blocking.append("Gemini API is not configured on the server.")
    if not settings.gemini_search_grounding_enabled:
        blocking.append("Search-grounded research is disabled.")

    profile = db.execute(
        select(BusinessProfile).where(BusinessProfile.organization_id == tenant.organization_id)
    ).scalar_one_or_none()
    active_market = (
        db.execute(
            select(OrganizationMarket).where(
                OrganizationMarket.organization_id == tenant.organization_id,
                OrganizationMarket.status == "active",
            )
        )
        .scalars()
        .first()
    )

    profile_ready = bool(profile and profile.website_url and active_market)
    if profile is None:
        blocking.append("Complete your Business Profile before starting AI discovery.")
    elif not profile.website_url:
        blocking.append("Add your business website URL in Business Profile.")
    if active_market is None:
        blocking.append("Configure at least one active target market.")

    if cap.available_total_slots <= 0:
        blocking.append(
            f"Workspace has reached its maximum of {cap.max_total_competitors} active competitors."
        )
    elif cap.available_auto_slots <= 0:
        blocking.append(
            f"Workspace has reached its maximum of {cap.max_auto_competitors} AI-discovered "
            "competitors."
        )

    active_job = (
        db.execute(
            select(CompetitorDiscoveryJob).where(
                CompetitorDiscoveryJob.organization_id == tenant.organization_id,
                CompetitorDiscoveryJob.status.in_(("queued", "running")),
            )
        )
        .scalars()
        .first()
    )
    if active_job is not None:
        blocking.append("A competitor discovery job is already running for this workspace.")

    # Daily job limit check
    since_24h = datetime.now(UTC) - timedelta(hours=24)
    recent_jobs_count = int(
        db.execute(
            select(func.count(CompetitorDiscoveryJob.id)).where(
                CompetitorDiscoveryJob.organization_id == tenant.organization_id,
                CompetitorDiscoveryJob.created_at >= since_24h,
                CompetitorDiscoveryJob.status != "cancelled",
            )
        ).scalar_one()
        or 0
    )
    if recent_jobs_count >= settings.competitor_discovery_max_jobs_per_day:
        blocking.append(
            f"Daily AI discovery limit ({settings.competitor_discovery_max_jobs_per_day} jobs/day) "
            "reached."
        )

    can_start = len(blocking) == 0
    return DiscoveryAvailabilityResponse(
        enabled=settings.competitor_discovery_enabled,
        max_total_competitors=cap.max_total_competitors,
        max_auto_competitors=cap.max_auto_competitors,
        active_total_competitors=cap.active_total_competitors,
        active_manual_competitors=cap.active_manual_competitors,
        active_auto_competitors=cap.active_auto_competitors,
        available_total_slots=cap.available_total_slots,
        available_auto_slots=cap.available_auto_slots,
        business_profile_ready=profile_ready,
        discovery_job_running=active_job is not None,
        active_job_id=active_job.id if active_job else None,
        can_start_discovery=can_start,
        blocking_reasons=blocking,
    )


def create_discovery_job(
    db: Session,
    *,
    tenant: TenantContext,
    payload: DiscoveryJobCreateRequest,
    settings: Settings,
    enqueue: bool = True,
) -> DiscoveryJobAcceptedResponse:
    if payload.idempotency_key:
        existing_idem = db.execute(
            select(CompetitorDiscoveryJob).where(
                CompetitorDiscoveryJob.organization_id == tenant.organization_id,
                CompetitorDiscoveryJob.idempotency_key == payload.idempotency_key,
            )
        ).scalar_one_or_none()
        if existing_idem is not None:
            return DiscoveryJobAcceptedResponse(
                job_id=existing_idem.id,
                status=existing_idem.status,
                requested_competitor_count=existing_idem.requested_competitor_count,
                effective_competitor_limit=existing_idem.effective_competitor_limit,
            )

    avail = get_discovery_availability(db, tenant=tenant, settings=settings)
    if avail.discovery_job_running:
        raise ConflictException("A competitor discovery job is already active for this workspace.")
    if not avail.can_start_discovery:
        raise BadRequestException(
            avail.blocking_reasons[0]
            if avail.blocking_reasons
            else "Discovery cannot be started right now."
        )

    # Cooldown check
    if settings.competitor_discovery_cooldown_minutes > 0:
        cooldown_cutoff = datetime.now(UTC) - timedelta(
            minutes=settings.competitor_discovery_cooldown_minutes
        )
        recent_completed = (
            db.execute(
                select(CompetitorDiscoveryJob).where(
                    CompetitorDiscoveryJob.organization_id == tenant.organization_id,
                    CompetitorDiscoveryJob.completed_at >= cooldown_cutoff,
                    CompetitorDiscoveryJob.status.in_(
                        ("completed", "completed_with_partial_results")
                    ),
                )
            )
            .scalars()
            .first()
        )
        if recent_completed is not None:
            raise BadRequestException(
                f"Please wait {settings.competitor_discovery_cooldown_minutes} minutes between "
                "completed discovery runs."
            )

    resolved = resolve_business_config(
        db,
        organization_id=tenant.organization_id,
        organization_market_id=payload.organization_market_id,
    )

    cap = get_workspace_competitor_capacity(
        db, organization_id=tenant.organization_id, settings=settings, lock_workspace=True
    )
    if cap.available_auto_slots <= 0:
        raise BadRequestException("No automatic competitor slots remain for this workspace.")

    effective_limit = min(payload.requested_competitor_count, cap.available_auto_slots)
    now = datetime.now(UTC)

    snapshot = {
        "business_name": resolved.business_profile.business_name,
        "website_url": resolved.website_url,
        "normalized_domain": resolved.normalized_domain,
        "industry": resolved.industry_name,
        "sub_industry": resolved.sub_industry_name,
        "business_model": resolved.business_profile.business_model,
        "profile_version_hash": resolved.profile_version_hash,
        "market": {
            "id": str(resolved.market.id),
            "country_code": resolved.market.country_code,
            "region_code": resolved.market.region_code,
            "language_code": resolved.market.language_code,
            "currency_code": resolved.market.currency_code,
        },
    }

    job = CompetitorDiscoveryJob(
        organization_id=tenant.organization_id,
        requested_by_user_id=tenant.user.id,
        business_profile_id=resolved.business_profile.id,
        organization_market_id=resolved.market.id,
        idempotency_key=payload.idempotency_key,
        configuration_snapshot_json=snapshot,
        status="queued",
        current_stage="validating_configuration",
        progress_percentage=STAGE_PROGRESS["validating_configuration"],
        requested_competitor_count=payload.requested_competitor_count,
        effective_competitor_limit=effective_limit,
        model_name=settings.gemini_model,
        prompt_version=PROMPT_VERSION,
        created_at=now,
        updated_at=now,
    )
    db.add(job)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictException(
            "A competitor discovery job is already active or idempotency key was reused."
        ) from exc

    record_audit_event(
        db,
        action="competitor_discovery.requested",
        resource_type="competitor_discovery_job",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=job.id,
        metadata={
            "market_country_code": resolved.market.country_code,
            "requested_count": payload.requested_competitor_count,
            "effective_limit": effective_limit,
        },
    )
    db.commit()

    if enqueue:
        enqueue_discovery_job(settings, job.id, tenant.organization_id)

    return DiscoveryJobAcceptedResponse(
        job_id=job.id,
        status=job.status,
        requested_competitor_count=job.requested_competitor_count,
        effective_competitor_limit=job.effective_competitor_limit,
    )


def _job_to_status_response(db: Session, job: CompetitorDiscoveryJob) -> DiscoveryJobStatusResponse:
    market = db.execute(
        select(OrganizationMarket).where(OrganizationMarket.id == job.organization_market_id)
    ).scalar_one_or_none()
    return DiscoveryJobStatusResponse(
        job_id=job.id,
        organization_market_id=job.organization_market_id,
        market_country_code=market.country_code if market else None,
        status=job.status,
        current_stage=job.current_stage,
        progress_percentage=job.progress_percentage,
        requested_competitor_count=job.requested_competitor_count,
        effective_competitor_limit=job.effective_competitor_limit,
        candidate_count=job.candidate_count,
        validated_candidate_count=job.validated_candidate_count,
        added_competitor_count=job.added_competitor_count,
        skipped_candidate_count=job.skipped_candidate_count,
        model_name=job.model_name,
        error_code=job.error_code,
        error_message=job.error_message,
        started_at=job.started_at,
        completed_at=job.completed_at,
        created_at=job.created_at,
    )


def get_discovery_job_status(
    db: Session, *, tenant: TenantContext, job_id: uuid.UUID
) -> DiscoveryJobStatusResponse:
    job = db.execute(
        select(CompetitorDiscoveryJob).where(
            CompetitorDiscoveryJob.id == job_id,
            CompetitorDiscoveryJob.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if job is None:
        raise NotFoundException("Discovery job not found.")
    return _job_to_status_response(db, job)


def list_discovery_jobs(
    db: Session,
    *,
    tenant: TenantContext,
    status_filter: str | None = None,
    market_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[DiscoveryJobStatusResponse], int]:
    stmt = select(CompetitorDiscoveryJob).where(
        CompetitorDiscoveryJob.organization_id == tenant.organization_id
    )
    if status_filter:
        stmt = stmt.where(CompetitorDiscoveryJob.status == status_filter)
    if market_id:
        stmt = stmt.where(CompetitorDiscoveryJob.organization_market_id == market_id)

    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one() or 0)
    rows = (
        db.execute(
            stmt.order_by(CompetitorDiscoveryJob.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return [_job_to_status_response(db, j) for j in rows], total


def cancel_discovery_job(
    db: Session, *, tenant: TenantContext, job_id: uuid.UUID
) -> DiscoveryJobStatusResponse:
    job = db.execute(
        select(CompetitorDiscoveryJob).where(
            CompetitorDiscoveryJob.id == job_id,
            CompetitorDiscoveryJob.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if job is None:
        raise NotFoundException("Discovery job not found.")
    if job.status not in ("queued", "running"):
        raise BadRequestException(f"Cannot cancel a discovery job in '{job.status}' status.")
    if job.current_stage in ("adding_competitors", "finalizing_results"):
        raise ConflictException(
            "Discovery job is already finalizing competitor persistence and cannot be cancelled."
        )

    now = datetime.now(UTC)
    job.status = "cancelled"
    job.completed_at = now
    job.updated_at = now
    record_audit_event(
        db,
        action="competitor_discovery.cancelled",
        resource_type="competitor_discovery_job",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=job.id,
    )
    db.commit()
    return _job_to_status_response(db, job)


def get_discovery_job_results(
    db: Session, *, tenant: TenantContext, job_id: uuid.UUID
) -> DiscoveryJobResultsResponse:
    job = db.execute(
        select(CompetitorDiscoveryJob).where(
            CompetitorDiscoveryJob.id == job_id,
            CompetitorDiscoveryJob.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if job is None:
        raise NotFoundException("Discovery job not found.")

    analysis = (
        db.execute(
            select(BusinessWebsiteAnalysis).where(
                BusinessWebsiteAnalysis.id == job.business_analysis_id,
                BusinessWebsiteAnalysis.organization_id == tenant.organization_id,
            )
        ).scalar_one_or_none()
        if job.business_analysis_id
        else None
    )

    candidates = (
        db.execute(
            select(CompetitorDiscoveryCandidate)
            .where(
                CompetitorDiscoveryCandidate.discovery_job_id == job.id,
                CompetitorDiscoveryCandidate.organization_id == tenant.organization_id,
            )
            .order_by(
                CompetitorDiscoveryCandidate.rank.asc().nulls_last(),
                CompetitorDiscoveryCandidate.relevance_score.desc().nulls_last(),
            )
        )
        .scalars()
        .all()
    )
    evidences = (
        db.execute(
            select(CompetitorDiscoveryEvidence).where(
                CompetitorDiscoveryEvidence.discovery_job_id == job.id,
                CompetitorDiscoveryEvidence.organization_id == tenant.organization_id,
            )
        )
        .scalars()
        .all()
    )
    ev_by_cand: dict[uuid.UUID, list[DiscoveryEvidenceResponse]] = {}
    for ev in evidences:
        if ev.candidate_id is None:
            continue
        ev_by_cand.setdefault(ev.candidate_id, []).append(
            DiscoveryEvidenceResponse(
                id=ev.id,
                source_url=ev.source_url,
                source_title=ev.source_title,
                evidence_type=ev.evidence_type,
                supported_claim=ev.supported_claim,
                short_evidence_summary=ev.short_evidence_summary,
                retrieval_method=ev.retrieval_method,
                observed_at=ev.observed_at,
                validation_status=ev.validation_status,
            )
        )

    added: list[DiscoveryCandidateResponse] = []
    skipped: list[DiscoveryCandidateResponse] = []
    for c in candidates:
        item = DiscoveryCandidateResponse(
            id=c.id,
            existing_brand_id=c.existing_brand_id,
            brand_name=c.brand_name,
            official_website_url=c.official_website_url,
            normalized_domain=c.normalized_domain,
            business_description=c.business_description,
            competitor_type=c.competitor_type,
            relevance_score=c.relevance_score,
            relevance_classification=c.relevance_classification,
            score_breakdown=c.score_breakdown_json or {},
            discovery_reason=c.discovery_reason,
            validation_status=c.validation_status,
            selection_status=c.selection_status,
            rejection_reason=c.rejection_reason,
            rank=c.rank,
            evidence=ev_by_cand.get(c.id, []),
        )
        if c.selection_status == "added":
            added.append(item)
        else:
            skipped.append(item)

    limitations = []
    if analysis and isinstance(analysis.extracted_business_profile_json, dict):
        limitations = list(analysis.extracted_business_profile_json.get("limitations") or [])

    return DiscoveryJobResultsResponse(
        job=_job_to_status_response(db, job),
        business_analysis_summary=analysis.extracted_business_profile_json if analysis else {},
        selected_market=(job.configuration_snapshot_json or {}).get("market", {}),
        added_competitors=added,
        skipped_competitors=skipped,
        research_limitations=limitations,
    )


def get_competitor_discovery_details(
    db: Session, *, tenant: TenantContext, competitor_id: uuid.UUID
) -> CompetitorDiscoveryDetailsResponse:
    comp = db.execute(
        select(Competitor).where(
            Competitor.id == competitor_id,
            Competitor.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if comp is None:
        raise NotFoundException("Competitor not found.")

    market = db.execute(
        select(OrganizationMarket).where(OrganizationMarket.id == comp.organization_market_id)
    ).scalar_one_or_none()
    market_dict = (
        {
            "id": str(market.id),
            "country_code": market.country_code,
            "region_code": market.region_code,
            "currency_code": market.currency_code,
        }
        if market
        else {}
    )

    breakdown: dict[str, Any] = {}
    supporting: list[DiscoveryEvidenceResponse] = []
    limitations: list[str] = []

    if comp.discovery_candidate_id is not None:
        cand = db.execute(
            select(CompetitorDiscoveryCandidate).where(
                CompetitorDiscoveryCandidate.id == comp.discovery_candidate_id,
                CompetitorDiscoveryCandidate.organization_id == tenant.organization_id,
            )
        ).scalar_one_or_none()
        if cand is not None:
            breakdown = cand.score_breakdown_json or {}
            evs = (
                db.execute(
                    select(CompetitorDiscoveryEvidence).where(
                        CompetitorDiscoveryEvidence.candidate_id == cand.id,
                        CompetitorDiscoveryEvidence.organization_id == tenant.organization_id,
                    )
                )
                .scalars()
                .all()
            )
            supporting = [
                DiscoveryEvidenceResponse(
                    id=ev.id,
                    source_url=ev.source_url,
                    source_title=ev.source_title,
                    evidence_type=ev.evidence_type,
                    supported_claim=ev.supported_claim,
                    short_evidence_summary=ev.short_evidence_summary,
                    retrieval_method=ev.retrieval_method,
                    observed_at=ev.observed_at,
                    validation_status=ev.validation_status,
                )
                for ev in evs
            ]

    return CompetitorDiscoveryDetailsResponse(
        competitor_id=comp.id,
        addition_method=comp.addition_method,
        discovery_job_id=comp.discovery_job_id,
        relevance_score=comp.relevance_score,
        relevance_classification=comp.relevance_classification,
        score_breakdown=breakdown,
        discovery_reason=comp.discovery_reason,
        supporting_evidence=supporting,
        discovered_at=comp.discovered_at,
        selected_market=market_dict,
        limitations=limitations,
    )


# --- Asynchronous Pipeline Orchestrator (M03E.32) ---


def _advance_stage(db: Session, job: CompetitorDiscoveryJob, stage: str) -> bool:
    """Persist real stage completion and return False if job was cancelled."""
    db.refresh(job)
    if job.status == "cancelled":
        return False
    job.current_stage = stage
    job.progress_percentage = STAGE_PROGRESS.get(stage, job.progress_percentage)
    job.updated_at = datetime.now(UTC)
    db.commit()
    return True


def _match_approved_global_brand(
    db: Session, *, brand_name: str, normalized_domain: str | None
) -> Brand | None:
    """Resolve an approved global Brand by domain, primary_domain, normalized_name, or alias."""
    if normalized_domain and normalized_domain not in SHARED_MARKETPLACE_DOMAINS:
        by_dom = db.execute(
            select(Brand).where(
                Brand.status == "approved",
                Brand.primary_domain == normalized_domain,
            )
        ).scalar_one_or_none()
        if by_dom is not None:
            return by_dom

        bd = (
            db.execute(
                select(BrandDomain)
                .join(Brand, Brand.id == BrandDomain.brand_id)
                .where(
                    Brand.status == "approved",
                    BrandDomain.domain == normalized_domain,
                )
            )
            .scalars()
            .first()
        )
        if bd is not None:
            return db.execute(select(Brand).where(Brand.id == bd.brand_id)).scalar_one_or_none()

    norm_name = normalize_brand_name(brand_name)
    by_name = db.execute(
        select(Brand).where(Brand.status == "approved", Brand.normalized_name == norm_name)
    ).scalar_one_or_none()
    if by_name is not None:
        return by_name

    alias = (
        db.execute(
            select(BrandAlias)
            .join(Brand, Brand.id == BrandAlias.brand_id)
            .where(Brand.status == "approved", BrandAlias.normalized_alias == norm_name)
        )
        .scalars()
        .first()
    )
    if alias is not None:
        return db.execute(select(Brand).where(Brand.id == alias.brand_id)).scalar_one_or_none()

    return None


def _verify_requester_still_authorized(db: Session, job: CompetitorDiscoveryJob) -> bool:
    """Revalidate that the requesting user still has active COMPETITORS_CREATE permission."""
    if job.requested_by_user_id is None:
        return False
    user = db.execute(
        select(User).where(User.id == job.requested_by_user_id, User.is_active.is_(True))
    ).scalar_one_or_none()
    if user is None:
        return False
    member = db.execute(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == job.organization_id,
            OrganizationMember.user_id == user.id,
            OrganizationMember.status == "active",
        )
    ).scalar_one_or_none()
    if member is None:
        return False
    return has_permission(member.role, Permission.COMPETITORS_CREATE)


def execute_discovery_job(
    db: Session,
    *,
    job_id: uuid.UUID,
    settings: Settings,
    gemini: GeminiService | None = None,
) -> CompetitorDiscoveryJob:
    """Execute the full end-to-end AI competitor discovery pipeline inside a worker transaction."""
    job = db.execute(
        select(CompetitorDiscoveryJob).where(CompetitorDiscoveryJob.id == job_id)
    ).scalar_one_or_none()
    if job is None:
        raise NotFoundException("Discovery job not found.")

    if job.status in ("completed", "completed_with_partial_results", "cancelled"):
        return job

    now = datetime.now(UTC)
    job.status = "running"
    job.started_at = job.started_at or now
    job.updated_at = now
    record_audit_event(
        db,
        action="competitor_discovery.started",
        resource_type="competitor_discovery_job",
        actor_user_id=job.requested_by_user_id,
        organization_id=job.organization_id,
        resource_id=job.id,
    )
    db.commit()

    gemini_svc = gemini or GeminiService(settings)

    try:
        # Stage 1: Validate configuration & authorization
        if not _verify_requester_still_authorized(db, job):
            raise BadRequestException(
                "Workspace membership or competitor creation permission was revoked."
            )
        resolved: ResolvedBusinessConfig = resolve_business_config(
            db,
            organization_id=job.organization_id,
            organization_market_id=job.organization_market_id,
        )

        # Stage 2 & 3: Analyze website & understand business
        if not _advance_stage(db, job, "analyzing_website"):
            return job
        analysis = get_or_create_business_analysis(
            db,
            organization_id=job.organization_id,
            config=resolved,
            gemini=gemini_svc,
            settings=settings,
            discovery_job_id=job.id,
        )
        job.business_analysis_id = analysis.id
        if not _advance_stage(db, job, "understanding_business"):
            return job

        # Stage 4: Market-aware search query generation
        if not _advance_stage(db, job, "researching_market"):
            return job

        existing_comps = (
            db.execute(select(Competitor).where(Competitor.organization_id == job.organization_id))
            .scalars()
            .all()
        )
        existing_names: set[str] = set()
        existing_domains: set[str] = set()
        archived_brand_ids: set[uuid.UUID] = set()
        archived_names: set[str] = set()
        active_brand_ids: set[uuid.UUID] = set()

        for ec in existing_comps:
            b = (
                db.execute(select(Brand).where(Brand.id == ec.brand_id)).scalar_one_or_none()
                if ec.brand_id
                else None
            )
            cname = b.name if b else (ec.custom_brand_name or "")
            cdom = b.primary_domain if b else None
            if not cdom and ec.custom_website_url:
                try:
                    _, _, cdom = normalize_website_url(ec.custom_website_url)
                except BadRequestException:
                    cdom = None
            if ec.tracking_status == "archived":
                if ec.brand_id:
                    archived_brand_ids.add(ec.brand_id)
                if cname:
                    archived_names.add(normalize_brand_name(cname))
            else:
                if ec.brand_id:
                    active_brand_ids.add(ec.brand_id)
                if cname:
                    existing_names.add(normalize_brand_name(cname))
                if cdom:
                    existing_domains.add(cdom)

        search_plan_prompt = (
            f"Business Profile:\n{json.dumps(analysis.extracted_business_profile_json, indent=2)}\n\n"
            f"Target Market: country={resolved.market.country_code}, "
            f"region={resolved.market.region_code}, language={resolved.market.language_code}, "
            f"currency={resolved.market.currency_code}\n"
            f"Generate up to {settings.competitor_discovery_max_search_queries} focused search queries."
        )
        plan_res = gemini_svc.generate_structured(
            operation="search_query_generation",
            system_prompt=SEARCH_PLAN_SYSTEM_PROMPT,
            user_prompt=search_plan_prompt,
            schema=SearchPlanOutput,
            db=db,
            organization_id=job.organization_id,
            discovery_job_id=job.id,
        )
        plan: SearchPlanOutput = plan_res.parsed  # type: ignore[assignment]
        queries = list(dict.fromkeys([q.strip() for q in plan.queries if q.strip()]))[
            : settings.competitor_discovery_max_search_queries
        ]

        # Stage 5: Grounded competitor research
        if not _advance_stage(db, job, "discovering_competitors"):
            return job

        research_prompt = (
            f"Customer Business Analysis:\n"
            f"{json.dumps(analysis.extracted_business_profile_json, indent=2)}\n\n"
            f"Authoritative Target Market: country={resolved.market.country_code}, "
            f"region={resolved.market.region_code}, language={resolved.market.language_code}, "
            f"currency={resolved.market.currency_code}\n"
            f"Exclude Own Brands: {[ob.brand_name for ob in resolved.own_brands]} "
            f"(domain: {resolved.normalized_domain})\n"
            f"Exclude Already Tracked Competitors: {sorted(existing_names)}\n"
            f"Suggested Search Queries:\n" + "\n".join(f"- {q}" for q in queries)
        )
        research_res = gemini_svc.generate_grounded_and_extract(
            operation="competitor_research",
            research_system_prompt=COMPETITOR_RESEARCH_SYSTEM_PROMPT,
            research_user_prompt=research_prompt,
            extraction_schema=CompetitorResearchOutput,
            db=db,
            organization_id=job.organization_id,
            discovery_job_id=job.id,
        )
        research_out: CompetitorResearchOutput = research_res.parsed  # type: ignore[assignment]
        raw_candidates = research_out.candidates[: settings.competitor_discovery_max_candidates]
        job.candidate_count = len(raw_candidates)
        db.commit()

        # Build verified grounding URL allowlist from actual search grounding metadata
        grounding_url_map = {c.url: c for c in research_res.citations}

        # Stage 6: Candidate identity & market validation
        if not _advance_stage(db, job, "validating_candidates"):
            return job

        own_names = {normalize_brand_name(resolved.business_profile.business_name)} | {
            normalize_brand_name(ob.brand_name) for ob in resolved.own_brands
        }
        own_domains = {resolved.normalized_domain}
        for ob in resolved.own_brands:
            if ob.website_url:
                try:
                    _, _, od = normalize_website_url(ob.website_url)
                    own_domains.add(od)
                except BadRequestException:
                    pass

        persisted_candidates: list[CompetitorDiscoveryCandidate] = []
        evidence_counts: dict[uuid.UUID, int] = {}
        seen_pool_keys: set[str] = set()

        for rc in raw_candidates:
            norm_name = normalize_brand_name(rc.brand_name)
            canonical_url: str | None = None
            norm_dom: str | None = None
            if rc.official_website_url:
                try:
                    canonical_url, _, norm_dom = normalize_website_url(rc.official_website_url)
                except BadRequestException:
                    canonical_url, norm_dom = None, None

            matched_brand = _match_approved_global_brand(
                db, brand_name=rc.brand_name, normalized_domain=norm_dom
            )

            cand = CompetitorDiscoveryCandidate(
                organization_id=job.organization_id,
                discovery_job_id=job.id,
                existing_brand_id=matched_brand.id if matched_brand else None,
                brand_name=rc.brand_name.strip()[:160],
                official_website_url=canonical_url,
                normalized_domain=norm_dom,
                business_description=rc.business_description.strip(),
                primary_industry=rc.primary_industry,
                primary_niche=rc.primary_niche,
                target_markets_json=list(rc.target_markets),
                business_model=rc.business_model,
                product_categories_json=list(rc.product_categories),
                competitor_type=rc.competitor_type,
                score_breakdown_json={},
                discovery_reason=rc.short_reason.strip(),
                validation_status="pending",
                selection_status="discovered",
            )
            db.add(cand)
            db.flush()

            # Persist only real grounding citations or validated official URLs
            ev_count = 0
            for src_url in rc.supporting_source_urls:
                if src_url in grounding_url_map:
                    g_cit = grounding_url_map[src_url]
                    db.add(
                        CompetitorDiscoveryEvidence(
                            organization_id=job.organization_id,
                            discovery_job_id=job.id,
                            candidate_id=cand.id,
                            source_url=g_cit.url,
                            source_title=g_cit.title,
                            evidence_type="search_grounding",
                            supported_claim=rc.market_evidence_summary or rc.short_reason,
                            short_evidence_summary=rc.short_reason[:400],
                            retrieval_method="gemini_search_grounding",
                            grounding_reference=g_cit.reference,
                            validation_status="verified",
                        )
                    )
                    ev_count += 1

            # Also attach general grounding citations if candidate URL domain matches a citation
            if ev_count == 0 and norm_dom:
                for g_url, g_cit in grounding_url_map.items():
                    if norm_dom in g_url.lower():
                        db.add(
                            CompetitorDiscoveryEvidence(
                                organization_id=job.organization_id,
                                discovery_job_id=job.id,
                                candidate_id=cand.id,
                                source_url=g_cit.url,
                                source_title=g_cit.title,
                                evidence_type="search_grounding",
                                supported_claim=rc.market_evidence_summary or rc.short_reason,
                                short_evidence_summary=rc.short_reason[:400],
                                retrieval_method="gemini_search_grounding",
                                grounding_reference=g_cit.reference,
                                validation_status="verified",
                            )
                        )
                        ev_count += 1
                        break

            evidence_counts[cand.id] = ev_count

            # Deterministic rejection checks
            pool_key = norm_dom or norm_name
            if norm_name in own_names or (norm_dom and norm_dom in own_domains):
                cand.validation_status = "rejected"
                cand.selection_status = "rejected"
                cand.rejection_reason = "Matches customer's own brand."
            elif norm_dom and norm_dom in SHARED_MARKETPLACE_DOMAINS:
                cand.validation_status = "rejected"
                cand.selection_status = "rejected"
                cand.rejection_reason = "Shared marketplace domain is not a unique brand identity."
            elif not canonical_url or not norm_dom:
                cand.validation_status = "rejected"
                cand.selection_status = "insufficient_evidence"
                cand.rejection_reason = "Missing valid official website URL."
            elif (
                (matched_brand and matched_brand.id in active_brand_ids)
                or norm_name in existing_names
                or (norm_dom and norm_dom in existing_domains)
            ):
                cand.validation_status = "valid"
                cand.selection_status = "duplicate"
                cand.rejection_reason = "Already tracked as an active competitor in this workspace."
            elif (matched_brand and matched_brand.id in archived_brand_ids) or (
                norm_name in archived_names
            ):
                cand.validation_status = "valid"
                cand.selection_status = "duplicate"
                cand.rejection_reason = (
                    "Matches an archived competitor. Restore it explicitly instead of re-adding."
                )
            elif pool_key in seen_pool_keys:
                cand.validation_status = "valid"
                cand.selection_status = "duplicate"
                cand.rejection_reason = "Duplicate candidate within the same discovery run."
            elif ev_count == 0:
                cand.validation_status = "rejected"
                cand.selection_status = "insufficient_evidence"
                cand.rejection_reason = "No verified grounding evidence supporting this candidate."
            else:
                # Target market filter (M03E.21)
                target_cc = resolved.market.country_code.upper()
                cand_markets_upper = {m.strip().upper() for m in rc.target_markets if m.strip()}
                market_ok = (
                    target_cc in cand_markets_upper
                    or "GLOBAL" in cand_markets_upper
                    or (
                        target_cc == "US"
                        and any(x in cand_markets_upper for x in ("USA", "UNITED STATES"))
                    )
                )
                if not market_ok:
                    cand.validation_status = "rejected"
                    cand.selection_status = "rejected"
                    cand.rejection_reason = (
                        f"Insufficient evidence of serving target market ({target_cc})."
                    )
                else:
                    seen_pool_keys.add(pool_key)
                    cand.validation_status = "valid"
                    cand.selection_status = "validated"

            persisted_candidates.append(cand)

        valid_candidates = [c for c in persisted_candidates if c.selection_status == "validated"]
        job.validated_candidate_count = len(valid_candidates)
        db.commit()

        # Stage 7: Relevance evaluation (batched Gemini evaluation + deterministic backend sum)
        if not _advance_stage(db, job, "calculating_relevance"):
            return job

        eligible_candidates: list[CompetitorDiscoveryCandidate] = []
        if valid_candidates:
            eval_payload = [
                {
                    "brand_name": c.brand_name,
                    "official_website_url": c.official_website_url,
                    "business_description": c.business_description,
                    "primary_industry": c.primary_industry,
                    "primary_niche": c.primary_niche,
                    "target_markets": c.target_markets_json,
                    "business_model": c.business_model,
                    "product_categories": c.product_categories_json,
                    "competitor_type": c.competitor_type,
                }
                for c in valid_candidates
            ]
            eval_prompt = (
                f"Customer Business Profile:\n"
                f"{json.dumps(analysis.extracted_business_profile_json, indent=2)}\n\n"
                f"Authoritative Target Market: {resolved.market.country_code}\n\n"
                "Validated Competitor Candidates:\n"
                + wrap_untrusted_content(
                    "UNTRUSTED_CANDIDATE_DATA", json.dumps(eval_payload, indent=2)
                )
            )
            eval_res = gemini_svc.generate_structured(
                operation="relevance_evaluation",
                system_prompt=RELEVANCE_EVALUATION_SYSTEM_PROMPT,
                user_prompt=eval_prompt,
                schema=BatchRelevanceEvaluationOutput,
                db=db,
                organization_id=job.organization_id,
                discovery_job_id=job.id,
            )
            eval_out: BatchRelevanceEvaluationOutput = eval_res.parsed  # type: ignore[assignment]
            eval_by_name = {normalize_brand_name(ev.brand_name): ev for ev in eval_out.evaluations}

            for cand in valid_candidates:
                ev_obj = eval_by_name.get(normalize_brand_name(cand.brand_name))
                if ev_obj is None:
                    cand.selection_status = "insufficient_evidence"
                    cand.rejection_reason = "Relevance evaluation was not returned for candidate."
                    continue
                try:
                    score, breakdown = compute_deterministic_relevance_score(ev_obj)
                except ValueError as err:
                    cand.selection_status = "rejected"
                    cand.rejection_reason = str(err)
                    continue

                cand.relevance_score = score
                cand.relevance_classification = classify_relevance_score(score)
                cand.score_breakdown_json = breakdown
                if ev_obj.summary_reason.strip():
                    cand.discovery_reason = ev_obj.summary_reason.strip()

                gate_ok, gate_reason = passes_evidence_quality_gate(
                    brand_name=cand.brand_name,
                    official_website_url=cand.official_website_url,
                    normalized_domain=cand.normalized_domain,
                    evidence_count=evidence_counts.get(cand.id, 0),
                    market_overlap_points=breakdown["market_overlap"]["points"],
                    product_similarity_points=breakdown["product_similarity"]["points"],
                    relevance_score=score,
                    min_relevance_score=settings.competitor_auto_add_min_relevance_score,
                )
                if not gate_ok:
                    cand.selection_status = (
                        "below_threshold"
                        if score < settings.competitor_auto_add_min_relevance_score
                        else "insufficient_evidence"
                    )
                    cand.rejection_reason = gate_reason
                    continue

                eligible_candidates.append(cand)

        # Stage 8: Deterministic ranking & duplicate re-check
        if not _advance_stage(db, job, "filtering_duplicates"):
            return job

        ranked = rank_eligible_candidates(eligible_candidates, evidence_counts)
        for idx, cand in enumerate(ranked, start=1):
            cand.rank = idx

        # Stage 9: Transactional capacity-locked automatic competitor addition (M03E.29 - M03E.30)
        if not _advance_stage(db, job, "adding_competitors"):
            return job

        # Revalidate requester authorization immediately before writing competitors
        if not _verify_requester_still_authorized(db, job):
            raise BadRequestException(
                "Authorization was revoked before competitors could be persisted."
            )

        cap = get_workspace_competitor_capacity(
            db, organization_id=job.organization_id, settings=settings, lock_workspace=True
        )
        slots_to_fill = min(job.effective_competitor_limit, cap.available_auto_slots)

        added_count = 0
        now_add = datetime.now(UTC)

        for cand in ranked:
            if added_count >= slots_to_fill:
                cand.selection_status = "capacity_exceeded"
                cand.rejection_reason = (
                    "Workspace automatic competitor capacity or requested limit reached."
                )
                continue

            # Idempotency check: skip if already added for this candidate
            already_added = db.execute(
                select(Competitor).where(
                    Competitor.organization_id == job.organization_id,
                    Competitor.discovery_candidate_id == cand.id,
                )
            ).scalar_one_or_none()
            if already_added is not None:
                cand.selection_status = "added"
                added_count += 1
                continue

            # Final duplicate check against live workspace state
            if cand.existing_brand_id is not None:
                dup = db.execute(
                    select(Competitor).where(
                        Competitor.organization_id == job.organization_id,
                        Competitor.brand_id == cand.existing_brand_id,
                        Competitor.organization_market_id == resolved.market.id,
                        Competitor.tracking_status != "archived",
                    )
                ).scalar_one_or_none()
                if dup is not None:
                    cand.selection_status = "duplicate"
                    cand.rejection_reason = "Brand was added concurrently in this market."
                    continue

            tracking_status = (
                "configured" if cand.existing_brand_id is not None else "pending_review"
            )
            comp = Competitor(
                organization_id=job.organization_id,
                brand_id=cand.existing_brand_id,
                organization_market_id=resolved.market.id,
                custom_brand_name=None if cand.existing_brand_id else cand.brand_name,
                custom_website_url=None if cand.existing_brand_id else cand.official_website_url,
                competitor_type=cand.competitor_type,
                priority="high" if (cand.relevance_score or 0) >= 85 else "medium",
                tracking_status=tracking_status,
                private_notes="",
                addition_method="ai_discovery",
                discovery_job_id=job.id,
                discovery_candidate_id=cand.id,
                relevance_score=cand.relevance_score,
                relevance_classification=cand.relevance_classification,
                discovery_reason=cand.discovery_reason,
                discovered_at=now_add,
                discovery_metadata_version=DISCOVERY_METADATA_VERSION,
                added_by_user_id=job.requested_by_user_id,
                created_at=now_add,
                updated_at=now_add,
            )
            db.add(comp)
            db.flush()
            cand.selection_status = "added"
            added_count += 1

            record_audit_event(
                db,
                action="competitor.auto_added",
                resource_type="competitor",
                actor_user_id=job.requested_by_user_id,
                organization_id=job.organization_id,
                resource_id=comp.id,
                metadata={
                    "discovery_job_id": str(job.id),
                    "relevance_score": cand.relevance_score,
                    "addition_method": "ai_discovery",
                },
            )

        # Stage 10: Finalize
        skipped_count = len(persisted_candidates) - added_count
        job.added_competitor_count = added_count
        job.skipped_candidate_count = max(0, skipped_count)
        job.current_stage = "finalizing_results"
        job.progress_percentage = 100
        job.completed_at = datetime.now(UTC)
        job.updated_at = job.completed_at

        if added_count >= slots_to_fill and added_count > 0:
            job.status = "completed"
        elif added_count > 0:
            job.status = "completed_with_partial_results"
        else:
            job.status = "completed_with_partial_results"

        record_audit_event(
            db,
            action=f"competitor_discovery.{job.status}",
            resource_type="competitor_discovery_job",
            actor_user_id=job.requested_by_user_id,
            organization_id=job.organization_id,
            resource_id=job.id,
            metadata={
                "candidate_count": job.candidate_count,
                "validated_count": job.validated_candidate_count,
                "added_count": job.added_competitor_count,
                "skipped_count": job.skipped_candidate_count,
            },
        )
        db.commit()
        return job

    except (GeminiServiceError, BadRequestException) as exc:
        db.rollback()
        failed_job = db.execute(
            select(CompetitorDiscoveryJob).where(CompetitorDiscoveryJob.id == job_id)
        ).scalar_one_or_none()
        if failed_job is not None:
            failed_job.status = "failed"
            failed_job.error_code = getattr(exc, "code", "discovery_failed")
            failed_job.error_message = getattr(exc, "message", str(exc))[:500]
            failed_job.completed_at = datetime.now(UTC)
            failed_job.updated_at = failed_job.completed_at
            record_audit_event(
                db,
                action="competitor_discovery.failed",
                resource_type="competitor_discovery_job",
                actor_user_id=failed_job.requested_by_user_id,
                organization_id=failed_job.organization_id,
                resource_id=failed_job.id,
                metadata={"error_code": failed_job.error_code},
            )
            db.commit()
            return failed_job
        raise
    except Exception as exc:
        logger.exception("Unexpected error during discovery job %s: %s", job_id, type(exc).__name__)
        db.rollback()
        failed_job = db.execute(
            select(CompetitorDiscoveryJob).where(CompetitorDiscoveryJob.id == job_id)
        ).scalar_one_or_none()
        if failed_job is not None:
            failed_job.status = "failed"
            failed_job.error_code = "internal_discovery_error"
            failed_job.error_message = (
                "An unexpected error occurred during competitor discovery. Please try again."
            )
            failed_job.completed_at = datetime.now(UTC)
            failed_job.updated_at = failed_job.completed_at
            record_audit_event(
                db,
                action="competitor_discovery.failed",
                resource_type="competitor_discovery_job",
                actor_user_id=failed_job.requested_by_user_id,
                organization_id=failed_job.organization_id,
                resource_id=failed_job.id,
                metadata={"error_code": "internal_discovery_error"},
            )
            db.commit()
            return failed_job
        raise
