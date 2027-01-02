"""Milestone 05 Intelligence Orchestrator, Run Lifecycle, Query & Workflow Service."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from redis import Redis
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.db.tenant_context import set_tenant_context
from app.models.brand import Brand
from app.models.business_profile import OrganizationMarket
from app.models.competitor import Competitor
from app.models.data_collection import DetectedChange, NormalizedProduct
from app.models.intelligence import (
    InsightEvidence,
    IntelligenceInsight,
    IntelligenceRun,
    MarketTrend,
    ProductOpportunity,
    SentimentAnalysis,
    StrategicRecommendation,
)
from app.schemas.intelligence import (
    InsightEvidenceResponse,
    IntelligenceInsightResponse,
    IntelligenceRunCreateRequest,
    IntelligenceRunResponse,
)
from app.services import intelligence_analyzers as analyzers
from app.services.audit_service import record_audit_event
from app.services.gemini_service import GeminiService
from app.services.usage_service import commit_usage, reserve_usage
from app.services.intelligence_evidence_service import compute_data_coverage
from app.services.intelligence_prompts import M05_PROMPT_VERSION

logger = logging.getLogger(__name__)

INTELLIGENCE_QUEUE_KEY = "signalintel:intelligence:queue"
INTELLIGENCE_PROCESSING_KEY = "signalintel:intelligence:processing"


def enqueue_intelligence_run(
    settings: Settings, run_id: uuid.UUID, organization_id: uuid.UUID
) -> bool:
    try:
        client = Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2)
        payload = json.dumps({"run_id": str(run_id), "organization_id": str(organization_id)})
        client.lpush(INTELLIGENCE_QUEUE_KEY, payload)
        client.close()
        return True
    except Exception as exc:
        logger.warning("Failed to enqueue intelligence run %s: %s", run_id, type(exc).__name__)
        return False


def _commit_with_rls(db: Session, org_id: uuid.UUID, user_id: uuid.UUID | None) -> None:
    db.commit()
    set_tenant_context(db, organization_id=org_id, user_id=user_id)


def _hydrate_run(run: IntelligenceRun) -> IntelligenceRunResponse:
    return IntelligenceRunResponse(
        id=run.id,
        organization_id=run.organization_id,
        market_id=run.market_id,
        run_type=run.run_type,
        analysis_period_start=run.analysis_period_start,
        analysis_period_end=run.analysis_period_end,
        selected_categories=list(run.selected_categories_json or []),
        data_coverage=run.data_coverage_json or {},
        warnings=list(run.warnings_json or []),
        status=run.status,
        current_stage=run.current_stage,
        progress_percentage=run.progress_percentage,
        evidence_count=run.evidence_count,
        insight_count=run.insight_count,
        recommendation_count=run.recommendation_count,
        gemini_requests_used=run.gemini_requests_used,
        model_name=run.model_name,
        prompt_version=run.prompt_version,
        error_code=run.error_code,
        error_message=run.error_message,
        started_at=run.started_at,
        completed_at=run.completed_at,
        created_at=run.created_at,
    )


def create_intelligence_run(
    db: Session,
    *,
    tenant: TenantContext,
    payload: IntelligenceRunCreateRequest,
    settings: Settings,
    enqueue: bool = True,
) -> IntelligenceRunResponse:
    if not settings.intelligence_engine_enabled:
        raise BadRequestException("Intelligence engine is currently disabled.")

    active_runs = int(
        db.execute(
            select(func.count(IntelligenceRun.id)).where(
                IntelligenceRun.organization_id == tenant.organization_id,
                IntelligenceRun.status.in_(("queued", "running")),
            )
        ).scalar_one()
        or 0
    )
    if active_runs >= settings.intelligence_max_concurrent_jobs:
        raise ConflictException(
            f"Maximum concurrent intelligence runs ({settings.intelligence_max_concurrent_jobs}) reached."
        )

    market_id = payload.market_id
    if market_id is None:
        primary_mkt = (
            db.execute(
                select(OrganizationMarket)
                .where(
                    OrganizationMarket.organization_id == tenant.organization_id,
                    OrganizationMarket.status == "active",
                )
                .order_by(OrganizationMarket.is_primary.desc(), OrganizationMarket.created_at.asc())
            )
            .scalars()
            .first()
        )
        market_id = primary_mkt.id if primary_mkt else None
    else:
        mkt = db.execute(
            select(OrganizationMarket).where(
                OrganizationMarket.id == market_id,
                OrganizationMarket.organization_id == tenant.organization_id,
            )
        ).scalar_one_or_none()
        if mkt is None:
            raise BadRequestException("Selected market does not belong to this workspace.")

    now = datetime.now(UTC)
    if payload.analysis_period and payload.analysis_period.start and payload.analysis_period.end:
        p_start = datetime.combine(payload.analysis_period.start, datetime.min.time(), tzinfo=UTC)
        p_end = datetime.combine(payload.analysis_period.end, datetime.max.time(), tzinfo=UTC)
        if p_end < p_start:
            raise BadRequestException("analysis_period.end must be >= analysis_period.start.")
    else:
        p_end = now
        p_start = now - timedelta(days=settings.intelligence_default_analysis_period_days)

    run = IntelligenceRun(
        organization_id=tenant.organization_id,
        requested_by_user_id=tenant.user.id,
        market_id=market_id,
        run_type=payload.run_type,
        analysis_period_start=p_start,
        analysis_period_end=p_end,
        selected_competitor_ids_json=[str(cid) for cid in payload.competitor_ids],
        selected_categories_json=list(dict.fromkeys(payload.categories)),
        status="queued",
        current_stage="validating_evidence",
        progress_percentage=5,
        model_name=settings.gemini_model,
        prompt_version=M05_PROMPT_VERSION,
        created_at=now,
        updated_at=now,
    )
    db.add(run)
    db.flush()

    if payload.run_type != "scheduled_analysis":
        usage_res = reserve_usage(
            db,
            organization_id=tenant.organization_id,
            metric="on_demand_analysis",
            quantity=1,
            idempotency_key=f"intel-run:{run.id}",
            settings=settings,
            job_id=str(run.id),
        )
        commit_usage(
            db,
            organization_id=tenant.organization_id,
            reservation_id=usage_res.id,
            resource_type="intelligence_run",
            resource_id=str(run.id),
        )

    record_audit_event(
        db,
        action="intelligence_run.requested",
        resource_type="intelligence_run",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=run.id,
        metadata={"run_type": run.run_type, "categories": run.selected_categories_json},
    )
    db.commit()

    if enqueue:
        enqueue_intelligence_run(settings, run.id, tenant.organization_id)

    return _hydrate_run(run)


def execute_intelligence_run(
    db: Session,
    *,
    run_id: uuid.UUID,
    settings: Settings,
    gemini: GeminiService | None = None,
) -> IntelligenceRun:
    """Execute all selected intelligence categories with failure isolation & RLS safety."""
    run = db.execute(
        select(IntelligenceRun).where(IntelligenceRun.id == run_id)
    ).scalar_one_or_none()
    if run is None:
        raise NotFoundException("Intelligence run not found.")
    if run.status in ("completed", "completed_with_warnings", "cancelled"):
        return run

    org_id = run.organization_id
    actor_id = run.requested_by_user_id
    now = datetime.now(UTC)
    run.status = "running"
    run.started_at = run.started_at or now
    run.progress_percentage = 10
    run.updated_at = now
    record_audit_event(
        db,
        action="intelligence_run.started",
        resource_type="intelligence_run",
        actor_user_id=actor_id,
        organization_id=org_id,
        resource_id=run.id,
    )
    _commit_with_rls(db, org_id, actor_id)

    warnings: list[str] = []
    all_insights: list[IntelligenceInsight] = []
    recommendations: list[StrategicRecommendation] = []

    try:
        comp_uuids = [uuid.UUID(c) for c in (run.selected_competitor_ids_json or [])]
        categories = set(run.selected_categories_json or [])

        # Stage 1: Coverage assessment & validated M04 evidence load
        coverage = compute_data_coverage(
            db,
            organization_id=org_id,
            period_start=run.analysis_period_start,
            period_end=run.analysis_period_end,
            competitor_ids=comp_uuids or None,
            settings=settings,
        )
        run.data_coverage_json = coverage.to_dict()
        run.evidence_count = coverage.valid_observations
        run.current_stage = "running_analyzers"
        run.progress_percentage = 25
        _commit_with_rls(db, org_id, actor_id)

        prod_q = select(NormalizedProduct).where(
            NormalizedProduct.organization_id == org_id,
            NormalizedProduct.is_removed.is_(False),
            NormalizedProduct.data_quality_status != "rejected",
        )
        ch_q = select(DetectedChange).where(
            DetectedChange.organization_id == org_id,
            DetectedChange.observed_at >= run.analysis_period_start,
            DetectedChange.observed_at <= run.analysis_period_end,
        )
        if comp_uuids:
            prod_q = prod_q.where(NormalizedProduct.competitor_id.in_(comp_uuids))
            ch_q = ch_q.where(DetectedChange.competitor_id.in_(comp_uuids))

        products = list(
            db.execute(prod_q.limit(settings.intelligence_max_observations_per_run)).scalars().all()
        )
        changes = list(
            db.execute(ch_q.limit(settings.intelligence_max_observations_per_run)).scalars().all()
        )

        # Execute each analyzer with failure isolation (M05.03)
        def _safe_run(name: str, fn) -> None:
            db.refresh(run)
            if run.status == "cancelled":
                return
            try:
                res = fn()
                if isinstance(res, tuple):
                    items, w = res
                    all_insights.extend(items)
                    warnings.extend(w)
                elif isinstance(res, list):
                    all_insights.extend(res)
                _commit_with_rls(db, org_id, actor_id)
            except Exception as exc:
                logger.warning(
                    "Analyzer '%s' failed for run %s: %s", name, run.id, type(exc).__name__
                )
                db.rollback()
                set_tenant_context(db, organization_id=org_id, user_id=actor_id)
                warnings.append(f"Analyzer '{name}' encountered an error and was skipped.")

        if "market_trend" in categories:
            _safe_run(
                "market_trend",
                lambda: analyzers.analyze_market_trends(
                    db,
                    run=run,
                    products=products,
                    changes=changes,
                    settings=settings,
                    gemini=gemini,
                ),
            )
            run.progress_percentage = 40
            _commit_with_rls(db, org_id, actor_id)

        if "pricing" in categories:
            _safe_run(
                "pricing",
                lambda: analyzers.analyze_pricing_intelligence(
                    db,
                    run=run,
                    products=products,
                    changes=changes,
                    settings=settings,
                    gemini=gemini,
                ),
            )
            run.progress_percentage = 55
            _commit_with_rls(db, org_id, actor_id)

        if "product_launch" in categories:
            _safe_run(
                "product_launch",
                lambda: analyzers.analyze_product_launches(
                    db,
                    run=run,
                    products=products,
                    changes=changes,
                    settings=settings,
                    gemini=gemini,
                ),
            )
            run.progress_percentage = 65
            _commit_with_rls(db, org_id, actor_id)

        if "customer_sentiment" in categories or "customer_complaint" in categories:
            _safe_run(
                "customer_sentiment",
                lambda: analyzers.analyze_sentiment_and_complaints(db, run=run, settings=settings),
            )
            run.progress_percentage = 72
            _commit_with_rls(db, org_id, actor_id)

        if "product_opportunity" in categories:
            _safe_run(
                "product_opportunity",
                lambda: analyzers.analyze_product_opportunities(
                    db, run=run, products=products, changes=changes
                ),
            )
            run.progress_percentage = 80
            _commit_with_rls(db, org_id, actor_id)

        if "advertising" in categories or "supplier" in categories:
            _safe_run(
                "advertising_and_supplier",
                lambda: analyzers.analyze_advertising_and_suppliers(
                    db,
                    run=run,
                    include_ads="advertising" in categories,
                    include_suppliers="supplier" in categories,
                ),
            )
            run.progress_percentage = 85
            _commit_with_rls(db, org_id, actor_id)

        if "competitor_strategy" in categories:
            _safe_run(
                "competitor_strategy",
                lambda: analyzers.analyze_competitor_strategy(
                    db,
                    run=run,
                    products=products,
                    changes=changes,
                    settings=settings,
                    gemini=gemini,
                ),
            )
            run.progress_percentage = 90
            _commit_with_rls(db, org_id, actor_id)

        # Strategic Recommendations
        db.refresh(run)
        if run.status == "cancelled":
            return run
        if "strategic_recommendation" in categories and all_insights:
            run.current_stage = "generating_recommendations"
            _commit_with_rls(db, org_id, actor_id)
            recommendations = analyzers.generate_strategic_recommendations(
                db, run=run, insights=all_insights, settings=settings, gemini=gemini
            )
            _commit_with_rls(db, org_id, actor_id)

        run.insight_count = len(all_insights)
        run.recommendation_count = len(recommendations)
        run.warnings_json = warnings
        run.current_stage = "completed"
        run.progress_percentage = 100
        run.status = "completed_with_warnings" if warnings else "completed"
        run.completed_at = datetime.now(UTC)
        run.updated_at = run.completed_at

        record_audit_event(
            db,
            action=f"intelligence_run.{run.status}",
            resource_type="intelligence_run",
            actor_user_id=actor_id,
            organization_id=org_id,
            resource_id=run.id,
            metadata={
                "insight_count": run.insight_count,
                "recommendation_count": run.recommendation_count,
                "warnings_count": len(warnings),
            },
        )
        db.commit()
        return run
    except Exception as exc:
        logger.exception("Intelligence run %s failed: %s", run_id, type(exc).__name__)
        db.rollback()
        set_tenant_context(db, organization_id=org_id, user_id=actor_id)
        failed = db.execute(
            select(IntelligenceRun).where(IntelligenceRun.id == run_id)
        ).scalar_one_or_none()
        if failed is not None:
            failed.status = "failed"
            failed.error_code = "intelligence_run_error"
            failed.error_message = (
                "An unexpected error occurred during market intelligence analysis."
            )
            failed.completed_at = datetime.now(UTC)
            failed.updated_at = failed.completed_at
            db.commit()
            return failed
        raise


# --- Query & Workflow APIs (M05.81 - M05.92) ---


def _hydrate_insight(db: Session, ins: IntelligenceInsight) -> IntelligenceInsightResponse:
    comp_name = None
    if ins.competitor_id:
        comp = db.execute(
            select(Competitor).where(Competitor.id == ins.competitor_id)
        ).scalar_one_or_none()
        if comp:
            if comp.brand_id:
                b = db.execute(select(Brand).where(Brand.id == comp.brand_id)).scalar_one_or_none()
                comp_name = b.name if b else comp.custom_brand_name
            else:
                comp_name = comp.custom_brand_name

    prod_name = None
    if ins.product_id:
        p = db.execute(
            select(NormalizedProduct).where(NormalizedProduct.id == ins.product_id)
        ).scalar_one_or_none()
        prod_name = p.product_name if p else None

    evs = (
        db.execute(
            select(InsightEvidence).where(
                InsightEvidence.organization_id == ins.organization_id,
                InsightEvidence.insight_id == ins.id,
            )
        )
        .scalars()
        .all()
    )
    return IntelligenceInsightResponse(
        id=ins.id,
        intelligence_run_id=ins.intelligence_run_id,
        market_id=ins.market_id,
        competitor_id=ins.competitor_id,
        competitor_name=comp_name,
        product_id=ins.product_id,
        product_name=prod_name,
        insight_category=ins.insight_category,
        version=ins.version,
        insight_title=ins.insight_title,
        insight_summary=ins.insight_summary,
        insight_details=ins.insight_details_json or {},
        priority=ins.priority,
        evidence_support_level=ins.evidence_support_level,
        relevance_score=ins.relevance_score,
        analysis_period_start=ins.analysis_period_start,
        analysis_period_end=ins.analysis_period_end,
        validation_status=ins.validation_status,
        first_generated_at=ins.first_generated_at,
        last_updated_at=ins.last_updated_at,
        evidence=[InsightEvidenceResponse.model_validate(e) for e in evs],
    )


def get_intelligence_overview(
    db: Session, *, tenant: TenantContext, settings: Settings
) -> dict[str, Any]:
    org_id = tenant.organization_id
    total_insights = int(
        db.execute(
            select(func.count(IntelligenceInsight.id)).where(
                IntelligenceInsight.organization_id == org_id
            )
        ).scalar_one()
        or 0
    )
    high_prio = int(
        db.execute(
            select(func.count(IntelligenceInsight.id)).where(
                IntelligenceInsight.organization_id == org_id,
                IntelligenceInsight.priority.in_(("critical", "high")),
            )
        ).scalar_one()
        or 0
    )
    cat_rows = db.execute(
        select(IntelligenceInsight.insight_category, func.count(IntelligenceInsight.id))
        .where(IntelligenceInsight.organization_id == org_id)
        .group_by(IntelligenceInsight.insight_category)
    ).all()
    by_category = {cat: int(cnt) for cat, cnt in cat_rows}

    total_opps = int(
        db.execute(
            select(func.count(ProductOpportunity.id)).where(
                ProductOpportunity.organization_id == org_id
            )
        ).scalar_one()
        or 0
    )
    latest_run = (
        db.execute(
            select(IntelligenceRun)
            .where(IntelligenceRun.organization_id == org_id)
            .order_by(IntelligenceRun.created_at.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    now = datetime.now(UTC)
    coverage = compute_data_coverage(
        db,
        organization_id=org_id,
        period_start=now - timedelta(days=settings.intelligence_default_analysis_period_days),
        period_end=now,
        settings=settings,
    )

    return {
        "total_insights": total_insights,
        "high_priority_insights": high_prio,
        "insights_by_category": by_category,
        "total_opportunities": total_opps,
        "latest_run": _hydrate_run(latest_run).model_dump(mode="json") if latest_run else None,
        "data_coverage": coverage.to_dict(),
    }


def list_runs(
    db: Session, *, tenant: TenantContext, page: int = 1, page_size: int = 20
) -> tuple[list[IntelligenceRunResponse], int]:
    stmt = select(IntelligenceRun).where(IntelligenceRun.organization_id == tenant.organization_id)
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one() or 0)
    rows = (
        db.execute(
            stmt.order_by(IntelligenceRun.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return [_hydrate_run(r) for r in rows], total


def get_run(db: Session, *, tenant: TenantContext, run_id: uuid.UUID) -> IntelligenceRunResponse:
    run = db.execute(
        select(IntelligenceRun).where(
            IntelligenceRun.id == run_id,
            IntelligenceRun.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if run is None:
        raise NotFoundException("Intelligence run not found.")
    return _hydrate_run(run)


def cancel_run(db: Session, *, tenant: TenantContext, run_id: uuid.UUID) -> IntelligenceRunResponse:
    run = db.execute(
        select(IntelligenceRun).where(
            IntelligenceRun.id == run_id,
            IntelligenceRun.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if run is None:
        raise NotFoundException("Intelligence run not found.")
    if run.status not in ("queued", "running"):
        raise BadRequestException(f"Cannot cancel an intelligence run in '{run.status}' status.")
    run.status = "cancelled"
    run.completed_at = datetime.now(UTC)
    run.updated_at = run.completed_at
    db.commit()
    return _hydrate_run(run)


def list_insights(
    db: Session,
    *,
    tenant: TenantContext,
    category: str | None = None,
    priority: str | None = None,
    competitor_id: uuid.UUID | None = None,
    evidence_support_level: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[IntelligenceInsightResponse], int]:
    stmt = select(IntelligenceInsight).where(
        IntelligenceInsight.organization_id == tenant.organization_id
    )
    if category:
        stmt = stmt.where(IntelligenceInsight.insight_category == category)
    if priority:
        stmt = stmt.where(IntelligenceInsight.priority == priority)
    if competitor_id:
        stmt = stmt.where(IntelligenceInsight.competitor_id == competitor_id)
    if evidence_support_level:
        stmt = stmt.where(IntelligenceInsight.evidence_support_level == evidence_support_level)

    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one() or 0)
    rows = (
        db.execute(
            stmt.order_by(IntelligenceInsight.last_updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return [_hydrate_insight(db, r) for r in rows], total


def get_insight(
    db: Session, *, tenant: TenantContext, insight_id: uuid.UUID
) -> IntelligenceInsightResponse:
    ins = db.execute(
        select(IntelligenceInsight).where(
            IntelligenceInsight.id == insight_id,
            IntelligenceInsight.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if ins is None:
        raise NotFoundException("Insight not found.")
    return _hydrate_insight(db, ins)


def list_trends(db: Session, *, tenant: TenantContext) -> list[dict[str, Any]]:
    rows = (
        db.execute(
            select(MarketTrend)
            .where(MarketTrend.organization_id == tenant.organization_id)
            .order_by(MarketTrend.created_at.desc())
            .limit(50)
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(t.id),
            "trend_title": t.trend_title,
            "category": t.category,
            "trend_classification": t.trend_classification,
            "trend_summary": t.trend_summary,
            "trend_metrics": t.trend_metrics_json,
            "relevance_score": t.relevance_score,
            "evidence_support_level": t.evidence_support_level,
            "analysis_period_start": t.analysis_period_start.isoformat(),
            "analysis_period_end": t.analysis_period_end.isoformat(),
            "created_at": t.created_at.isoformat(),
        }
        for t in rows
    ]


def list_sentiment(db: Session, *, tenant: TenantContext) -> list[dict[str, Any]]:
    rows = (
        db.execute(
            select(SentimentAnalysis)
            .where(SentimentAnalysis.organization_id == tenant.organization_id)
            .order_by(SentimentAnalysis.created_at.desc())
            .limit(20)
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(s.id),
            "review_count": s.review_count,
            "positive_count": s.positive_count,
            "neutral_count": s.neutral_count,
            "negative_count": s.negative_count,
            "complaint_categories": s.complaint_categories_json,
            "recurring_pain_points": s.recurring_pain_points_json,
            "limitations": s.limitations_json,
            "analysis_period_start": s.analysis_period_start.isoformat(),
            "analysis_period_end": s.analysis_period_end.isoformat(),
            "created_at": s.created_at.isoformat(),
        }
        for s in rows
    ]


def list_opportunities(db: Session, *, tenant: TenantContext) -> list[dict[str, Any]]:
    rows = (
        db.execute(
            select(ProductOpportunity)
            .where(ProductOpportunity.organization_id == tenant.organization_id)
            .order_by(
                ProductOpportunity.opportunity_score.desc(), ProductOpportunity.created_at.desc()
            )
            .limit(50)
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(o.id),
            "opportunity_title": o.opportunity_title,
            "opportunity_type": o.opportunity_type,
            "opportunity_description": o.opportunity_description,
            "customer_problem": o.customer_problem,
            "competitor_gap": o.competitor_gap,
            "suggested_solution": o.suggested_solution,
            "score_breakdown": o.score_breakdown_json,
            "opportunity_score": o.opportunity_score,
            "opportunity_classification": o.opportunity_classification,
            "priority": o.priority,
            "supporting_evidence": o.supporting_evidence_json,
            "risks": o.risks_json,
            "limitations": o.limitations_json,
            "status": o.status,
            "created_at": o.created_at.isoformat(),
        }
        for o in rows
    ]


def update_opportunity_status(
    db: Session, *, tenant: TenantContext, opportunity_id: uuid.UUID, status_val: str
) -> dict[str, Any]:
    opp = db.execute(
        select(ProductOpportunity).where(
            ProductOpportunity.id == opportunity_id,
            ProductOpportunity.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if opp is None:
        raise NotFoundException("Product opportunity not found.")
    opp.status = status_val
    opp.updated_at = datetime.now(UTC)
    record_audit_event(
        db,
        action="product_opportunity.status_updated",
        resource_type="product_opportunity",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=opp.id,
        metadata={"status": status_val},
    )
    db.commit()
    return {"id": str(opp.id), "status": opp.status}


def list_recommendations(db: Session, *, tenant: TenantContext) -> list[dict[str, Any]]:
    rows = (
        db.execute(
            select(StrategicRecommendation)
            .where(StrategicRecommendation.organization_id == tenant.organization_id)
            .order_by(StrategicRecommendation.created_at.desc())
            .limit(50)
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(r.id),
            "recommendation_title": r.recommendation_title,
            "recommendation_description": r.recommendation_description,
            "recommendation_category": r.recommendation_category,
            "business_objective": r.business_objective,
            "supporting_insight_ids": r.supporting_insight_ids_json,
            "suggested_actions": r.suggested_actions_json,
            "potential_risks": r.potential_risks_json,
            "limitations": r.limitations_json,
            "priority": r.priority,
            "evidence_support_level": r.evidence_support_level,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


def update_recommendation_status(
    db: Session, *, tenant: TenantContext, recommendation_id: uuid.UUID, status_val: str
) -> dict[str, Any]:
    rec = db.execute(
        select(StrategicRecommendation).where(
            StrategicRecommendation.id == recommendation_id,
            StrategicRecommendation.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if rec is None:
        raise NotFoundException("Strategic recommendation not found.")
    rec.status = status_val
    rec.updated_at = datetime.now(UTC)
    record_audit_event(
        db,
        action=f"recommendation.{status_val}",
        resource_type="strategic_recommendation",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=rec.id,
        metadata={"status": status_val},
    )
    db.commit()
    return {"id": str(rec.id), "status": rec.status}
