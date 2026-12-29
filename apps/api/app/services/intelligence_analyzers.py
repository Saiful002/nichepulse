"""All 10 specialized SignalIntel Milestone 05 intelligence analyzers (M05.12 - M05.60).

Deterministic Python computes all aggregations, Decimal pricing metrics, comparability,
scores, and deduplication. Gemini is invoked strictly for bounded semantic interpretation
when valid evidence exists and budget permits.
"""

from __future__ import annotations

import json
import logging
import uuid
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from statistics import median
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.brand import Brand
from app.models.business_profile import BusinessProfile
from app.models.competitor import Competitor
from app.models.data_collection import (
    DetectedChange,
    NormalizedProduct,
    PriceSnapshot,
    RawObservation,
)
from app.models.data_source import DataSource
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
    OpportunityDimensionAssessment,
    RecommendationBatchAI,
    SemanticInterpretationOutput,
)
from app.services.discovery_prompts import wrap_untrusted_content
from app.services.gemini_service import GeminiService, GeminiServiceError
from app.services.intelligence_evidence_service import (
    assess_evidence_support_level,
    classify_product_comparability,
    compute_canonical_fingerprint,
    compute_opportunity_score,
    filter_hallucinated_ids,
)
from app.services.intelligence_prompts import (
    ALL_M05_PROMPTS,
    M05_PROMPT_VERSION,
    STRATEGIC_RECOMMENDATION_PROMPT,
)

logger = logging.getLogger(__name__)


def _competitor_name(db: Session, comp_id: uuid.UUID | None) -> str:
    if comp_id is None:
        return "Workspace Competitors"
    comp = db.execute(select(Competitor).where(Competitor.id == comp_id)).scalar_one_or_none()
    if comp is None:
        return "Unknown Competitor"
    if comp.brand_id:
        b = db.execute(select(Brand).where(Brand.id == comp.brand_id)).scalar_one_or_none()
        if b:
            return b.name
    return comp.custom_brand_name or "Unnamed Competitor"


def _maybe_gemini_interpret(
    db: Session,
    *,
    run: IntelligenceRun,
    category: str,
    evidence_package: dict[str, Any],
    valid_obs_ids: set[str],
    settings: Settings,
    gemini: GeminiService | None,
) -> tuple[str | None, str | None, list[str]]:
    """Bounded Gemini semantic interpretation with budget guard & hallucination filtering."""
    if gemini is None and not settings.gemini_api_key.strip():
        return None, None, []
    if run.gemini_requests_used >= settings.intelligence_max_gemini_requests_per_run:
        return None, None, ["Gemini per-run request budget reached; deterministic summary used."]

    svc = gemini or GeminiService(settings)
    prompt = ALL_M05_PROMPTS.get(category, ALL_M05_PROMPTS["market_trend"])
    user_prompt = (
        f"Intelligence Category: {category}\n"
        f"Analysis Period: {run.analysis_period_start.date()} to {run.analysis_period_end.date()}\n"
        + wrap_untrusted_content(
            "UNTRUSTED_EVIDENCE_DATA", json.dumps(evidence_package, default=str)[:8000]
        )
    )
    try:
        res = svc.generate_structured(
            operation=f"m05_{category}",
            system_prompt=prompt,
            user_prompt=user_prompt,
            schema=SemanticInterpretationOutput,
            db=db,
            organization_id=run.organization_id,
        )
        run.gemini_requests_used += 1
        parsed: SemanticInterpretationOutput = res.parsed  # type: ignore[assignment]
        _, had_bad_ids = filter_hallucinated_ids(parsed.supporting_observation_ids, valid_obs_ids)
        lims = list(parsed.limitations)
        if had_bad_ids:
            lims.append("Unsupported observation ID references were removed during validation.")
        return parsed.interpretation.strip(), parsed.potential_implication.strip(), lims
    except GeminiServiceError as exc:
        logger.warning("Gemini interpretation skipped for %s (%s)", category, exc.code)
        return None, None, [f"AI semantic interpretation unavailable ({exc.code})."]


def _persist_deduped_insight(
    db: Session,
    *,
    run: IntelligenceRun,
    category: str,
    fingerprint_parts: tuple[object, ...],
    title: str,
    summary: str,
    details: dict[str, Any],
    priority: str,
    evidence_support_level: str,
    relevance_score: int,
    competitor_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    evidence_items: list[dict[str, Any]] | None = None,
) -> IntelligenceInsight:
    """Persist insight with canonical fingerprint deduplication & version preservation (M05.56)."""
    fp = compute_canonical_fingerprint(category, *fingerprint_parts)
    existing = (
        db.execute(
            select(IntelligenceInsight)
            .where(
                IntelligenceInsight.organization_id == run.organization_id,
                IntelligenceInsight.insight_fingerprint == fp,
            )
            .order_by(IntelligenceInsight.version.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )

    now = datetime.now(UTC)
    if existing is not None and existing.insight_summary == summary:
        existing.last_updated_at = now
        db.flush()
        return existing

    next_version = (existing.version + 1) if existing is not None else 1
    insight = IntelligenceInsight(
        organization_id=run.organization_id,
        intelligence_run_id=run.id,
        market_id=run.market_id,
        competitor_id=competitor_id,
        product_id=product_id,
        insight_category=category,
        insight_fingerprint=fp,
        version=next_version,
        insight_title=title[:240],
        insight_summary=summary,
        insight_details_json=details,
        priority=priority,
        evidence_support_level=evidence_support_level,
        relevance_score=max(0, min(100, relevance_score)),
        analysis_period_start=run.analysis_period_start,
        analysis_period_end=run.analysis_period_end,
        model_name=run.model_name,
        prompt_version=M05_PROMPT_VERSION,
        validation_status="validated",
        first_generated_at=existing.first_generated_at if existing else now,
        last_updated_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(insight)
    db.flush()

    for ev in evidence_items or []:
        db.add(
            InsightEvidence(
                organization_id=run.organization_id,
                insight_id=insight.id,
                observation_id=ev.get("observation_id"),
                detected_change_id=ev.get("detected_change_id"),
                source_id=ev.get("source_id"),
                source_url=str(ev.get("source_url") or "")[:1024],
                evidence_type=str(ev.get("evidence_type") or "observation"),
                supported_claim=str(ev.get("supported_claim") or ""),
                evidence_summary=str(ev.get("evidence_summary") or ""),
                observed_at=ev.get("observed_at") or now,
                created_at=now,
            )
        )
    db.flush()
    return insight


# --- 1. Market Trend Analyzer (M05.12 - M05.16) ---


def analyze_market_trends(
    db: Session,
    *,
    run: IntelligenceRun,
    products: list[NormalizedProduct],
    changes: list[DetectedChange],
    settings: Settings,
    gemini: GeminiService | None,
) -> list[IntelligenceInsight]:
    created: list[IntelligenceInsight] = []
    if not products and not changes:
        return created

    by_category: dict[str, list[NormalizedProduct]] = defaultdict(list)
    for p in products:
        cat = (p.product_category or p.entity_type or "Uncategorized").strip()
        by_category[cat].append(p)

    for cat, cat_prods in by_category.items():
        comp_ids = {p.competitor_id for p in cat_prods}
        cat_prod_ids = {p.id for p in cat_prods}
        cat_changes = [c for c in changes if c.product_id in cat_prod_ids]
        launch_cnt = sum(1 for c in cat_changes if c.event_type == "product_discovered")
        promo_cnt = sum(
            1 for c in cat_changes if c.event_type in ("discount_started", "promotion_detected")
        )
        obs_cnt = len(cat_prods) + len(cat_changes)

        # Conservative classification (never claim seasonal from < 2 historical cycles)
        if obs_cnt < settings.intelligence_min_trend_observations:
            classification = "uncertain"
        elif launch_cnt >= 2 and len(comp_ids) >= 2:
            classification = "growing"
        elif launch_cnt >= 1 or promo_cnt >= 1:
            classification = "emerging"
        else:
            classification = "stable"

        support = assess_evidence_support_level(
            observation_count=obs_cnt,
            competitor_count=len(comp_ids),
            has_verified_price_or_change=bool(cat_changes),
        )
        relevance = min(100, 45 + len(comp_ids) * 15 + min(30, obs_cnt * 5))
        metrics = {
            "products_observed": len(cat_prods),
            "competitor_participation": len(comp_ids),
            "new_products_in_period": launch_cnt,
            "promotional_events": promo_cnt,
            "total_category_changes": len(cat_changes),
        }
        base_summary = (
            f"Observed {len(cat_prods)} product(s) across {len(comp_ids)} monitored competitor(s) "
            f"in '{cat}' with {launch_cnt} new product discovery event(s) and {promo_cnt} "
            f"promotional signal(s) during the analysis window."
        )
        valid_ids = {str(c.current_observation_id) for c in cat_changes if c.current_observation_id}
        ai_interp, ai_imp, ai_lims = _maybe_gemini_interpret(
            db,
            run=run,
            category="market_trend",
            evidence_package={
                "category": cat,
                "metrics": metrics,
                "classification": classification,
            },
            valid_obs_ids=valid_ids,
            settings=settings,
            gemini=gemini,
        )

        trend = MarketTrend(
            organization_id=run.organization_id,
            market_id=run.market_id,
            intelligence_run_id=run.id,
            trend_title=f"{cat} — {classification.capitalize()} Competitor Activity",
            category=cat[:120],
            trend_classification=classification,
            trend_summary=ai_interp or base_summary,
            trend_metrics_json=metrics,
            relevance_score=relevance,
            evidence_support_level=support,
            analysis_period_start=run.analysis_period_start,
            analysis_period_end=run.analysis_period_end,
        )
        db.add(trend)
        db.flush()

        ev_items = [
            {
                "observation_id": c.current_observation_id,
                "detected_change_id": c.id,
                "source_id": c.source_id,
                "source_url": c.resource_url,
                "evidence_type": c.event_type,
                "supported_claim": c.change_summary,
                "evidence_summary": c.change_summary,
                "observed_at": c.observed_at,
            }
            for c in cat_changes[:5]
        ] or [
            {
                "source_id": p.source_id,
                "source_url": p.product_url,
                "evidence_type": "normalized_product",
                "supported_claim": f"Observed {p.product_name} in category {cat}.",
                "evidence_summary": p.product_name,
                "observed_at": p.last_observed_at,
            }
            for p in cat_prods[:5]
        ]

        ins = _persist_deduped_insight(
            db,
            run=run,
            category="market_trend",
            fingerprint_parts=(cat, classification, run.analysis_period_start.date()),
            title=trend.trend_title,
            summary=ai_interp or base_summary,
            details={
                "trend_id": str(trend.id),
                "category": cat,
                "trend_classification": classification,
                "calculated_metrics": metrics,
                "ai_implication": ai_imp,
                "limitations": [
                    "Reflects monitored competitors only; does not measure total market size.",
                    *ai_lims,
                ],
            },
            priority="high" if classification in ("growing", "emerging") else "medium",
            evidence_support_level=support,
            relevance_score=relevance,
            evidence_items=ev_items,
        )
        created.append(ins)
    return created


# --- 2. Competitor Pricing Analyzer (M05.17 - M05.22) ---


def analyze_pricing_intelligence(
    db: Session,
    *,
    run: IntelligenceRun,
    products: list[NormalizedProduct],
    changes: list[DetectedChange],
    settings: Settings,
    gemini: GeminiService | None,
) -> list[IntelligenceInsight]:
    created: list[IntelligenceInsight] = []
    priced_products = [p for p in products if p.current_price is not None and p.currency]
    if not priced_products:
        return created

    # Group strictly by currency (never mix currencies)
    by_currency: dict[str, list[NormalizedProduct]] = defaultdict(list)
    for p in priced_products:
        by_currency[p.currency.upper()].append(p)

    for currency, cur_prods in by_currency.items():
        all_prices = [p.current_price for p in cur_prods if p.current_price is not None]
        med_price = (
            Decimal(str(median(all_prices))).quantize(Decimal("0.01")) if all_prices else None
        )

        # Group per competitor
        by_comp: dict[uuid.UUID, list[NormalizedProduct]] = defaultdict(list)
        for p in cur_prods:
            by_comp[p.competitor_id].append(p)

        for comp_id, comp_prods in by_comp.items():
            comp_name = _competitor_name(db, comp_id)
            comp_prices = [p.current_price for p in comp_prods if p.current_price is not None]
            if not comp_prices:
                continue
            comp_med = Decimal(str(median(comp_prices))).quantize(Decimal("0.01"))
            comp_min = min(comp_prices)
            comp_max = max(comp_prices)
            on_sale_cnt = sum(1 for p in comp_prods if p.is_on_sale)

            # Positioning requires comparable peers; otherwise insufficient_evidence
            comparable_peers = [
                other
                for other in cur_prods
                if other.competitor_id != comp_id
                and any(
                    classify_product_comparability(cp, other) == "high_comparability"
                    for cp in comp_prods
                )
            ]
            if not comparable_peers or med_price is None or med_price <= Decimal("0"):
                positioning = "insufficient_evidence"
            elif comp_med > med_price * Decimal("1.20"):
                positioning = "premium"
            elif comp_med < med_price * Decimal("0.80"):
                positioning = "budget"
            else:
                positioning = "mid_market"

            comp_price_changes = [
                c
                for c in changes
                if c.competitor_id == comp_id
                and c.event_type in ("price_increased", "price_decreased", "discount_started")
            ]

            metrics = {
                "currency": currency,
                "priced_products_count": len(comp_prods),
                "min_observed_price": str(comp_min),
                "max_observed_price": str(comp_max),
                "median_observed_price": str(comp_med),
                "products_on_sale": on_sale_cnt,
                "price_positioning": positioning,
                "price_change_events": len(comp_price_changes),
            }
            base_summary = (
                f"{comp_name} has {len(comp_prods)} priced product(s) in {currency} "
                f"(observed range {currency} {comp_min}–{comp_max}, median {currency} {comp_med}; "
                f"{on_sale_cnt} on sale, {len(comp_price_changes)} price/discount change event(s))."
            )
            valid_ids = {
                str(c.current_observation_id)
                for c in comp_price_changes
                if c.current_observation_id
            }
            ai_interp, ai_imp, ai_lims = _maybe_gemini_interpret(
                db,
                run=run,
                category="pricing",
                evidence_package={"competitor": comp_name, "metrics": metrics},
                valid_obs_ids=valid_ids,
                settings=settings,
                gemini=gemini,
            )

            support = assess_evidence_support_level(
                observation_count=len(comp_prods) + len(comp_price_changes),
                competitor_count=1 + (1 if comparable_peers else 0),
                has_verified_price_or_change=True,
            )
            ev_items = [
                {
                    "source_id": p.source_id,
                    "source_url": p.product_url,
                    "evidence_type": "price_observation",
                    "supported_claim": f"{p.product_name} observed at {currency} {p.current_price}.",
                    "evidence_summary": f"{p.product_name}: {currency} {p.current_price}",
                    "observed_at": p.last_observed_at,
                }
                for p in comp_prods[:5]
            ]

            ins = _persist_deduped_insight(
                db,
                run=run,
                category="pricing",
                fingerprint_parts=(comp_id, currency, comp_med, len(comp_price_changes)),
                title=f"Pricing Intelligence: {comp_name} ({currency})",
                summary=ai_interp or base_summary,
                details={
                    "competitor_name": comp_name,
                    "calculated_metrics": metrics,
                    "ai_implication": ai_imp,
                    "limitations": [
                        "Observed public prices only; does not account for customer cost or margin.",
                        *ai_lims,
                    ],
                },
                priority="high" if comp_price_changes else "medium",
                evidence_support_level=support,
                relevance_score=80 if comp_price_changes else 65,
                competitor_id=comp_id,
                evidence_items=ev_items,
            )
            created.append(ins)
    return created


# --- 3. Product Launch Analyzer (M05.23 - M05.25) ---


def analyze_product_launches(
    db: Session,
    *,
    run: IntelligenceRun,
    products: list[NormalizedProduct],
    changes: list[DetectedChange],
    settings: Settings,
    gemini: GeminiService | None,
) -> list[IntelligenceInsight]:
    created: list[IntelligenceInsight] = []
    launch_changes = [c for c in changes if c.event_type == "product_discovered"]
    prod_by_id = {p.id: p for p in products}

    for ch in launch_changes[:10]:
        prod = prod_by_id.get(ch.product_id) if ch.product_id else None
        comp_name = _competitor_name(db, ch.competitor_id)
        prod_name = (
            prod.product_name
            if prod
            else (ch.current_value_json or {}).get("product_name", "Unknown")
        )

        # Never equate first_observed with confirmed launch unless direct launch wording exists
        text_blob = f"{prod.product_name if prod else ''} {prod.promo_text if prod else ''}".lower()
        if any(k in text_blob for k in ("new launch", "just launched", "introducing")):
            launch_cls = "likely_new_launch"
        else:
            launch_cls = "newly_discovered"

        summary = (
            f"SignalIntel first observed '{prod_name}' from {comp_name} on "
            f"{ch.observed_at.date()} (classification: {launch_cls.replace('_', ' ')})."
        )
        ins = _persist_deduped_insight(
            db,
            run=run,
            category="product_launch",
            fingerprint_parts=(ch.competitor_id, ch.product_id or ch.resource_url),
            title=f"Product Discovery: {prod_name} ({comp_name})",
            summary=summary,
            details={
                "competitor_name": comp_name,
                "product_name": prod_name,
                "product_category": prod.product_category if prod else None,
                "launch_classification": launch_cls,
                "first_observed_at": ch.observed_at.isoformat(),
                "confirmed_launch_date": None,
                "observed_price": str(prod.current_price) if prod and prod.current_price else None,
                "currency": prod.currency if prod else None,
                "limitations": [
                    "First-observed timestamp reflects SignalIntel discovery date, not confirmed brand launch date."
                ],
            },
            priority="medium",
            evidence_support_level="moderate_evidence_support",
            relevance_score=72,
            competitor_id=ch.competitor_id,
            product_id=ch.product_id,
            evidence_items=[
                {
                    "observation_id": ch.current_observation_id,
                    "detected_change_id": ch.id,
                    "source_id": ch.source_id,
                    "source_url": ch.resource_url,
                    "evidence_type": "product_discovered",
                    "supported_claim": ch.change_summary,
                    "evidence_summary": prod_name,
                    "observed_at": ch.observed_at,
                }
            ],
        )
        created.append(ins)
    return created


# --- 4 & 5. Customer Sentiment & Complaint Analyzer (M05.26 - M05.30) ---


def analyze_sentiment_and_complaints(
    db: Session,
    *,
    run: IntelligenceRun,
    settings: Settings,
) -> tuple[list[IntelligenceInsight], list[str]]:
    """Analyze authorized review observations only; report data-limited honestly when unavailable."""
    warnings: list[str] = []
    review_obs = (
        db.execute(
            select(RawObservation)
            .join(DataSource, DataSource.id == RawObservation.source_id)
            .where(
                RawObservation.organization_id == run.organization_id,
                RawObservation.extraction_status == "succeeded",
                DataSource.source_type == "public_review_platform",
                RawObservation.retrieved_at >= run.analysis_period_start,
                RawObservation.retrieved_at <= run.analysis_period_end,
            )
        )
        .scalars()
        .all()
    )

    # Deduplicate syndicated identical review excerpts by content_hash
    unique_reviews = list({r.content_hash: r for r in review_obs}.values())
    if len(unique_reviews) < settings.intelligence_min_review_sample_size:
        warnings.append(
            f"Customer sentiment analysis is data-limited: {len(unique_reviews)} authorized "
            f"review observation(s) available (minimum required: {settings.intelligence_min_review_sample_size})."
        )
        db.add(
            SentimentAnalysis(
                organization_id=run.organization_id,
                intelligence_run_id=run.id,
                review_count=len(unique_reviews),
                positive_count=0,
                neutral_count=0,
                negative_count=0,
                complaint_categories_json={},
                recurring_pain_points_json=[],
                limitations_json=warnings,
                analysis_period_start=run.analysis_period_start,
                analysis_period_end=run.analysis_period_end,
            )
        )
        db.flush()
        return [], warnings

    # Lightweight deterministic sentiment & complaint keyword classification on deduplicated reviews
    pos = neg = neu = 0
    complaint_counts: Counter[str] = Counter()
    complaint_keywords = {
        "packaging": ("leak", "broken", "pump", "bottle", "packaging"),
        "shipping": ("shipping", "late", "damaged box", "delivery"),
        "pricing": ("expensive", "overpriced", "price", "not worth"),
        "usability": ("confusing", "instructions", "sticky", "smell", "texture"),
        "quality": ("rash", "irritation", "expired", "ineffective"),
    }
    for r in unique_reviews:
        txt = (r.raw_excerpt or "").lower()
        matched_complaint = False
        for cat, kws in complaint_keywords.items():
            if any(k in txt for k in kws):
                complaint_counts[cat] += 1
                matched_complaint = True
        if matched_complaint or any(w in txt for w in ("disappointed", "terrible", "worst", "bad")):
            neg += 1
        elif any(w in txt for w in ("love", "great", "amazing", "excellent", "best")):
            pos += 1
        else:
            neu += 1

    pain_points = [
        {"complaint_category": k, "unique_review_count": v}
        for k, v in complaint_counts.most_common(5)
    ]
    sa = SentimentAnalysis(
        organization_id=run.organization_id,
        intelligence_run_id=run.id,
        review_count=len(unique_reviews),
        positive_count=pos,
        neutral_count=neu,
        negative_count=neg,
        complaint_categories_json=dict(complaint_counts),
        recurring_pain_points_json=pain_points,
        limitations_json=[
            "Reflects only authorized public review observations collected in period."
        ],
        analysis_period_start=run.analysis_period_start,
        analysis_period_end=run.analysis_period_end,
    )
    db.add(sa)
    db.flush()

    ins = _persist_deduped_insight(
        db,
        run=run,
        category="customer_sentiment",
        fingerprint_parts=("sentiment", len(unique_reviews), pos, neg),
        title=f"Customer Sentiment Summary ({len(unique_reviews)} Authorized Reviews)",
        summary=(
            f"Analyzed {len(unique_reviews)} unique authorized reviews: "
            f"{pos} positive, {neu} neutral, {neg} negative."
        ),
        details={
            "review_count": len(unique_reviews),
            "positive_count": pos,
            "neutral_count": neu,
            "negative_count": neg,
            "recurring_pain_points": pain_points,
        },
        priority="high" if neg > pos else "medium",
        evidence_support_level="moderate_evidence_support",
        relevance_score=75,
        evidence_items=[
            {
                "observation_id": r.id,
                "source_id": r.source_id,
                "source_url": r.resource_url,
                "evidence_type": "authorized_review",
                "supported_claim": "Authorized review observation included in sentiment sample.",
                "evidence_summary": (r.raw_excerpt or "")[:200],
                "observed_at": r.retrieved_at,
            }
            for r in unique_reviews[:5]
        ],
    )
    return [ins], warnings


# --- 6. Product Opportunity Analyzer (M05.31 - M05.36) ---


def analyze_product_opportunities(
    db: Session,
    *,
    run: IntelligenceRun,
    products: list[NormalizedProduct],
    changes: list[DetectedChange],
) -> list[IntelligenceInsight]:
    created: list[IntelligenceInsight] = []
    if not products:
        return created

    # Opportunity signal 1: Out-of-stock / availability gap on priced competitor products
    oos_prods = [p for p in products if p.availability_status == "out_of_stock"]
    if oos_prods:
        assess = OpportunityDimensionAssessment(
            pain_point_evidence=15,
            competitor_market_gap=18,
            repeated_demand_signals=14,
            product_differentiation_potential=12,
            market_relevance=9,
            supporting_evidence_quality=8,
        )
        score, cls, breakdown = compute_opportunity_score(assess)
        fp = compute_canonical_fingerprint(
            "availability_gap", len(oos_prods), oos_prods[0].product_name
        )
        existing = db.execute(
            select(ProductOpportunity).where(
                ProductOpportunity.organization_id == run.organization_id,
                ProductOpportunity.opportunity_fingerprint == fp,
            )
        ).scalar_one_or_none()
        if existing is None:
            opp = ProductOpportunity(
                organization_id=run.organization_id,
                market_id=run.market_id,
                intelligence_run_id=run.id,
                opportunity_fingerprint=fp,
                opportunity_title=f"Competitor Stockout Opportunity ({oos_prods[0].product_name})",
                opportunity_type="market_segment_opportunity",
                opportunity_description=(
                    f"{len(oos_prods)} monitored competitor product(s) were observed out of stock, "
                    "creating a potential short-term availability capture window."
                ),
                customer_problem="Customers searching for out-of-stock competitor SKUs need reliable alternatives.",
                competitor_gap=f"Observed out-of-stock status on {', '.join(p.product_name for p in oos_prods[:3])}.",
                suggested_solution="Highlight in-stock comparable offerings and verify fulfillment readiness.",
                score_breakdown_json=breakdown,
                opportunity_score=score,
                opportunity_classification=cls,
                priority="high" if score >= 75 else "medium",
                supporting_evidence_json=[
                    {"product_name": p.product_name, "url": p.product_url} for p in oos_prods[:5]
                ],
                risks_json=[
                    "Competitor may restock quickly; verify demand before inventory commitments."
                ],
                limitations_json=[
                    "Heuristic prioritization score based on observed availability only."
                ],
                status="new",
            )
            db.add(opp)
            db.flush()

            created.append(
                _persist_deduped_insight(
                    db,
                    run=run,
                    category="product_opportunity",
                    fingerprint_parts=("opp_oos", fp),
                    title=opp.opportunity_title,
                    summary=opp.opportunity_description,
                    details={"opportunity_id": str(opp.id), "score": score, "breakdown": breakdown},
                    priority=opp.priority,
                    evidence_support_level="moderate_evidence_support",
                    relevance_score=score,
                    evidence_items=[
                        {
                            "source_id": p.source_id,
                            "source_url": p.product_url,
                            "evidence_type": "availability_observation",
                            "supported_claim": f"{p.product_name} observed out_of_stock.",
                            "evidence_summary": p.product_name,
                            "observed_at": p.last_observed_at,
                        }
                        for p in oos_prods[:3]
                    ],
                )
            )

    # Opportunity signal 2: Price positioning gap when high-priced single-SKU products are observed
    priced = [p for p in products if p.current_price is not None and p.currency]
    if priced:
        top_p = max(priced, key=lambda x: x.current_price or Decimal("0"))
        assess = OpportunityDimensionAssessment(
            pain_point_evidence=10,
            competitor_market_gap=15,
            repeated_demand_signals=12,
            product_differentiation_potential=12,
            market_relevance=9,
            supporting_evidence_quality=8,
        )
        score, cls, breakdown = compute_opportunity_score(assess)
        fp = compute_canonical_fingerprint(
            "price_positioning_gap", top_p.product_name, top_p.current_price
        )
        existing = db.execute(
            select(ProductOpportunity).where(
                ProductOpportunity.organization_id == run.organization_id,
                ProductOpportunity.opportunity_fingerprint == fp,
            )
        ).scalar_one_or_none()
        if existing is None:
            opp = ProductOpportunity(
                organization_id=run.organization_id,
                market_id=run.market_id,
                intelligence_run_id=run.id,
                opportunity_fingerprint=fp,
                opportunity_title=f"Value-Tier Positioning Opportunity vs {top_p.product_name}",
                opportunity_type="price_positioning_opportunity",
                opportunity_description=(
                    f"Observed {top_p.product_name} priced at {top_p.currency} {top_p.current_price}. "
                    "Evaluate differentiated mid-market bundle or value positioning."
                ),
                customer_problem="Price-sensitive buyers evaluating higher-priced specialty SKUs.",
                competitor_gap=f"Observed public price point of {top_p.currency} {top_p.current_price}.",
                suggested_solution="Compare formulation, size, and bundle value before setting price tiers.",
                score_breakdown_json=breakdown,
                opportunity_score=score,
                opportunity_classification=cls,
                priority="medium",
                supporting_evidence_json=[
                    {
                        "product_name": top_p.product_name,
                        "price": str(top_p.current_price),
                        "url": top_p.product_url,
                    }
                ],
                risks_json=[
                    "Do not cut price without validating unit economics and customer willingness to pay."
                ],
                limitations_json=[
                    "Heuristic prioritization score; not a sales or profit guarantee."
                ],
                status="new",
            )
            db.add(opp)
            db.flush()

            created.append(
                _persist_deduped_insight(
                    db,
                    run=run,
                    category="product_opportunity",
                    fingerprint_parts=("opp_price", fp),
                    title=opp.opportunity_title,
                    summary=opp.opportunity_description,
                    details={"opportunity_id": str(opp.id), "score": score, "breakdown": breakdown},
                    priority=opp.priority,
                    evidence_support_level="moderate_evidence_support",
                    relevance_score=score,
                    competitor_id=top_p.competitor_id,
                    product_id=top_p.id,
                    evidence_items=[
                        {
                            "source_id": top_p.source_id,
                            "source_url": top_p.product_url,
                            "evidence_type": "price_observation",
                            "supported_claim": f"Observed {top_p.product_name} at {top_p.currency} {top_p.current_price}.",
                            "evidence_summary": f"{top_p.product_name}: {top_p.currency} {top_p.current_price}",
                            "observed_at": top_p.last_observed_at,
                        }
                    ],
                )
            )
    return created


# --- 7 & 8. Advertising & Supplier Intelligence (M05.37 - M05.44) ---


def analyze_advertising_and_suppliers(
    db: Session,
    *,
    run: IntelligenceRun,
    include_ads: bool,
    include_suppliers: bool,
) -> tuple[list[IntelligenceInsight], list[str]]:
    created: list[IntelligenceInsight] = []
    warnings: list[str] = []

    if include_ads:
        ad_obs = (
            db.execute(
                select(RawObservation)
                .join(DataSource, DataSource.id == RawObservation.source_id)
                .where(
                    RawObservation.organization_id == run.organization_id,
                    RawObservation.extraction_status == "succeeded",
                    DataSource.source_type == "public_advertising_library",
                )
            )
            .scalars()
            .all()
        )
        if not ad_obs:
            warnings.append(
                "Advertising intelligence is data-limited: no authorized public advertising library observations exist yet."
            )
        else:
            ins = _persist_deduped_insight(
                db,
                run=run,
                category="advertising",
                fingerprint_parts=("ads", len(ad_obs), ad_obs[0].content_hash),
                title=f"Public Advertising Activity ({len(ad_obs)} Authorized Observations)",
                summary=f"Observed {len(ad_obs)} public advertising record(s) from authorized sources.",
                details={
                    "observation_count": len(ad_obs),
                    "limitations": [
                        "Public creative visibility only; ad spend, impressions, and ROAS are not inferred."
                    ],
                },
                priority="informational",
                evidence_support_level="limited_evidence_support",
                relevance_score=60,
                evidence_items=[
                    {
                        "observation_id": o.id,
                        "source_id": o.source_id,
                        "source_url": o.resource_url,
                        "evidence_type": "public_ad",
                        "supported_claim": "Public advertising library observation.",
                        "evidence_summary": (o.raw_excerpt or "")[:200],
                        "observed_at": o.retrieved_at,
                    }
                    for o in ad_obs[:5]
                ],
            )
            created.append(ins)

    if include_suppliers:
        sup_obs = (
            db.execute(
                select(RawObservation)
                .join(DataSource, DataSource.id == RawObservation.source_id)
                .where(
                    RawObservation.organization_id == run.organization_id,
                    RawObservation.extraction_status == "succeeded",
                    DataSource.source_type == "supplier_directory",
                )
            )
            .scalars()
            .all()
        )
        if not sup_obs:
            warnings.append(
                "Supplier intelligence is data-limited: no authorized public supplier directory observations exist yet."
            )
        else:
            ins = _persist_deduped_insight(
                db,
                run=run,
                category="supplier",
                fingerprint_parts=("sup", len(sup_obs), sup_obs[0].content_hash),
                title=f"Public Supplier Candidates ({len(sup_obs)} Authorized Records)",
                summary=f"Identified {len(sup_obs)} public supplier record(s) requiring independent verification.",
                details={
                    "supplier_count": len(sup_obs),
                    "verification_classification": "potential_supplier",
                    "limitations": [
                        "Research intelligence only; does not guarantee supplier reliability or manufacturing capability."
                    ],
                },
                priority="informational",
                evidence_support_level="limited_evidence_support",
                relevance_score=55,
                evidence_items=[
                    {
                        "observation_id": o.id,
                        "source_id": o.source_id,
                        "source_url": o.resource_url,
                        "evidence_type": "supplier_record",
                        "supported_claim": "Authorized public supplier directory observation.",
                        "evidence_summary": (o.raw_excerpt or "")[:200],
                        "observed_at": o.retrieved_at,
                    }
                    for o in sup_obs[:5]
                ],
            )
            created.append(ins)

    return created, warnings


# --- 9. Competitor Strategy Analyzer (M05.45 - M05.47) ---


def analyze_competitor_strategy(
    db: Session,
    *,
    run: IntelligenceRun,
    products: list[NormalizedProduct],
    changes: list[DetectedChange],
    settings: Settings,
    gemini: GeminiService | None,
) -> list[IntelligenceInsight]:
    created: list[IntelligenceInsight] = []
    comp_ids = sorted({p.competitor_id for p in products} | {c.competitor_id for c in changes})

    for comp_id in comp_ids:
        comp_name = _competitor_name(db, comp_id)
        comp_prods = [p for p in products if p.competitor_id == comp_id]
        comp_changes = [c for c in changes if c.competitor_id == comp_id]
        if not comp_prods and not comp_changes:
            continue

        launches = sum(1 for c in comp_changes if c.event_type == "product_discovered")
        discounts = sum(
            1 for c in comp_changes if c.event_type in ("discount_started", "price_decreased")
        )
        increases = sum(1 for c in comp_changes if c.event_type == "price_increased")

        if discounts >= 1:
            signal = "discount_led_promotion_signal"
        elif increases >= 1:
            signal = "premium_positioning_signal"
        elif launches >= 1:
            signal = "product_expansion_signal"
        else:
            signal = "catalog_maintenance_signal"

        summary = (
            f"Observed {signal.replace('_', ' ')} for {comp_name}: "
            f"{len(comp_prods)} tracked product(s), {launches} discovery event(s), "
            f"{discounts} discount/price-drop event(s), {increases} price-increase event(s)."
        )
        valid_ids = {
            str(c.current_observation_id) for c in comp_changes if c.current_observation_id
        }
        ai_interp, ai_imp, ai_lims = _maybe_gemini_interpret(
            db,
            run=run,
            category="competitor_strategy",
            evidence_package={"competitor": comp_name, "signal": signal, "summary": summary},
            valid_obs_ids=valid_ids,
            settings=settings,
            gemini=gemini,
        )

        ins = _persist_deduped_insight(
            db,
            run=run,
            category="competitor_strategy",
            fingerprint_parts=(comp_id, signal, len(comp_changes)),
            title=f"Competitor Strategy Signal: {comp_name}",
            summary=ai_interp or summary,
            details={
                "competitor_name": comp_name,
                "strategy_signal": signal,
                "ai_implication": ai_imp,
                "limitations": [
                    "Observable public signals only; does not represent confirmed internal competitor strategy.",
                    *ai_lims,
                ],
            },
            priority="high" if discounts or increases else "medium",
            evidence_support_level=assess_evidence_support_level(
                observation_count=len(comp_prods) + len(comp_changes),
                has_verified_price_or_change=bool(comp_changes),
            ),
            relevance_score=78 if comp_changes else 62,
            competitor_id=comp_id,
            evidence_items=[
                {
                    "source_id": p.source_id,
                    "source_url": p.product_url,
                    "evidence_type": "strategy_observation",
                    "supported_claim": f"Tracked product {p.product_name} for {comp_name}.",
                    "evidence_summary": p.product_name,
                    "observed_at": p.last_observed_at,
                }
                for p in comp_prods[:3]
            ],
        )
        created.append(ins)
    return created


# --- 10. Strategic Recommendation Engine (M05.57 - M05.60) ---


def generate_strategic_recommendations(
    db: Session,
    *,
    run: IntelligenceRun,
    insights: list[IntelligenceInsight],
    settings: Settings,
    gemini: GeminiService | None,
) -> list[StrategicRecommendation]:
    if not insights:
        return []

    profile = db.execute(
        select(BusinessProfile).where(BusinessProfile.organization_id == run.organization_id)
    ).scalar_one_or_none()
    objective = profile.primary_business_goal if profile else "monitor_competitors"
    valid_insight_ids = {str(i.id) for i in insights}

    recs_to_save: list[dict[str, Any]] = []

    # Try Gemini advisory recommendations if configured & within budget
    if (gemini is not None or settings.gemini_api_key.strip()) and (
        run.gemini_requests_used < settings.intelligence_max_gemini_requests_per_run
    ):
        svc = gemini or GeminiService(settings)
        compact_insights = [
            {
                "id": str(i.id),
                "category": i.insight_category,
                "title": i.insight_title,
                "summary": i.insight_summary,
                "priority": i.priority,
            }
            for i in insights[:10]
        ]
        user_prompt = (
            f"Customer Business: {profile.business_name if profile else 'Workspace Business'}\n"
            f"Primary Objective: {objective}\n"
            "Validated Insights:\n"
            + wrap_untrusted_content(
                "UNTRUSTED_EVIDENCE_DATA", json.dumps(compact_insights, indent=2)
            )
        )
        try:
            res = svc.generate_structured(
                operation="m05_strategic_recommendations",
                system_prompt=STRATEGIC_RECOMMENDATION_PROMPT,
                user_prompt=user_prompt,
                schema=RecommendationBatchAI,
                db=db,
                organization_id=run.organization_id,
            )
            run.gemini_requests_used += 1
            batch: RecommendationBatchAI = res.parsed  # type: ignore[assignment]
            for item in batch.recommendations:
                clean_ids, _ = filter_hallucinated_ids(
                    item.supporting_insight_ids, valid_insight_ids
                )
                if not clean_ids:
                    clean_ids = [str(insights[0].id)]
                recs_to_save.append(
                    {
                        "title": item.title,
                        "description": item.description,
                        "category": item.recommendation_category,
                        "actions": item.suggested_actions,
                        "risks": item.potential_risks,
                        "insight_ids": clean_ids,
                        "limitations": item.limitations,
                    }
                )
        except GeminiServiceError as exc:
            logger.warning(
                "Gemini recommendations unavailable (%s); using deterministic advisory.", exc.code
            )

    # Deterministic evidence-backed fallback recommendation when Gemini is not configured
    if not recs_to_save:
        pricing_ins = [i for i in insights if i.insight_category == "pricing"]
        launch_ins = [i for i in insights if i.insight_category == "product_launch"]
        if pricing_ins:
            recs_to_save.append(
                {
                    "title": "Review Competitive Pricing & Value Positioning",
                    "description": (
                        f"Based on {len(pricing_ins)} pricing intelligence insight(s), benchmark "
                        "your product sizes, bundles, and margin structure against observed "
                        "competitor price points before making pricing adjustments."
                    ),
                    "category": "pricing_review",
                    "actions": [
                        "Compare comparable SKU specifications and unit sizes.",
                        "Monitor observed competitor prices over the next 2 collection cycles.",
                    ],
                    "risks": ["Avoid reactive price reductions without unit-margin analysis."],
                    "insight_ids": [str(i.id) for i in pricing_ins[:3]],
                    "limitations": [
                        "Advisory only; based on publicly observed competitor pricing."
                    ],
                }
            )
        if launch_ins:
            recs_to_save.append(
                {
                    "title": "Track Newly Discovered Competitor Products",
                    "description": (
                        f"SignalIntel observed {len(launch_ins)} newly discovered competitor "
                        "product(s). Evaluate feature overlap and customer reception."
                    ),
                    "category": "competitor_monitoring",
                    "actions": [
                        "Review product positioning and ingredient/feature claims.",
                        "Enable recurring price and availability monitoring on approved sources.",
                    ],
                    "risks": ["First-observed products may be existing SKUs newly indexed."],
                    "insight_ids": [str(i.id) for i in launch_ins[:3]],
                    "limitations": [
                        "Advisory only; requires human review before product roadmap action."
                    ],
                }
            )

    persisted: list[StrategicRecommendation] = []
    for r in recs_to_save:
        fp = compute_canonical_fingerprint(r["category"], r["title"], sorted(r["insight_ids"]))
        existing = db.execute(
            select(StrategicRecommendation).where(
                StrategicRecommendation.organization_id == run.organization_id,
                StrategicRecommendation.recommendation_fingerprint == fp,
            )
        ).scalar_one_or_none()
        if existing is not None:
            persisted.append(existing)
            continue

        rec = StrategicRecommendation(
            organization_id=run.organization_id,
            intelligence_run_id=run.id,
            recommendation_fingerprint=fp,
            recommendation_title=r["title"][:240],
            recommendation_description=r["description"],
            recommendation_category=r["category"],
            business_objective=objective,
            supporting_insight_ids_json=r["insight_ids"],
            suggested_actions_json=r["actions"],
            potential_risks_json=r["risks"],
            limitations_json=r["limitations"],
            priority="high" if r["category"] == "pricing_review" else "medium",
            evidence_support_level="moderate_evidence_support",
            status="new",
        )
        db.add(rec)
        db.flush()
        persisted.append(rec)

    return persisted
