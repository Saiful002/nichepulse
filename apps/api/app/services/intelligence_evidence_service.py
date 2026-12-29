"""Evidence validation, data coverage, deterministic opportunity scoring & hallucination controls."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.competitor import Competitor
from app.models.data_collection import (
    CollectionJob,
    DetectedChange,
    NormalizedProduct,
    PriceSnapshot,
    RawObservation,
)
from app.models.data_source import DataSource, SourceSubscription
from app.schemas.intelligence import OpportunityDimensionAssessment


@dataclass(frozen=True)
class DataCoverageSummary:
    monitored_competitors: int
    approved_sources: int
    valid_observations: int
    products_observed: int
    products_with_price_history: int
    products_with_category: int
    review_observations: int
    advertising_observations: int
    supplier_observations: int
    collection_failures: int
    missing_evidence_categories: list[str]
    scope_disclaimer: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "monitored_competitors": self.monitored_competitors,
            "approved_sources": self.approved_sources,
            "valid_observations": self.valid_observations,
            "products_observed": self.products_observed,
            "products_with_price_history": self.products_with_price_history,
            "products_with_category": self.products_with_category,
            "review_observations": self.review_observations,
            "advertising_observations": self.advertising_observations,
            "supplier_observations": self.supplier_observations,
            "collection_failures": self.collection_failures,
            "missing_evidence_categories": self.missing_evidence_categories,
            "scope_disclaimer": self.scope_disclaimer,
        }


def compute_data_coverage(
    db: Session,
    *,
    organization_id: uuid.UUID,
    period_start: datetime,
    period_end: datetime,
    competitor_ids: list[uuid.UUID] | None = None,
    settings: Settings,
) -> DataCoverageSummary:
    """Assess real Milestone 04 data coverage before running intelligence analyzers (M05.07)."""
    comp_q = select(func.count(Competitor.id)).where(
        Competitor.organization_id == organization_id,
        Competitor.tracking_status != "archived",
    )
    if competitor_ids:
        comp_q = comp_q.where(Competitor.id.in_(competitor_ids))
    monitored_competitors = int(db.execute(comp_q).scalar_one() or 0)

    approved_sources = int(
        db.execute(
            select(func.count(SourceSubscription.id))
            .join(DataSource, DataSource.id == SourceSubscription.data_source_id)
            .where(
                SourceSubscription.organization_id == organization_id,
                SourceSubscription.is_enabled.is_(True),
                DataSource.lifecycle_status == "approved",
            )
        ).scalar_one()
        or 0
    )

    obs_q = select(func.count(RawObservation.id)).where(
        RawObservation.organization_id == organization_id,
        RawObservation.extraction_status == "succeeded",
        RawObservation.data_quality_status != "rejected",
        RawObservation.retrieved_at >= period_start,
        RawObservation.retrieved_at <= period_end,
    )
    if competitor_ids:
        obs_q = obs_q.where(RawObservation.competitor_id.in_(competitor_ids))
    valid_observations = int(db.execute(obs_q).scalar_one() or 0)

    prod_q = select(func.count(NormalizedProduct.id)).where(
        NormalizedProduct.organization_id == organization_id,
        NormalizedProduct.is_removed.is_(False),
    )
    if competitor_ids:
        prod_q = prod_q.where(NormalizedProduct.competitor_id.in_(competitor_ids))
    products_observed = int(db.execute(prod_q).scalar_one() or 0)

    priced_q = select(func.count(func.distinct(PriceSnapshot.product_id))).where(
        PriceSnapshot.organization_id == organization_id,
        PriceSnapshot.observed_at >= period_start,
        PriceSnapshot.observed_at <= period_end,
    )
    if competitor_ids:
        priced_q = priced_q.where(PriceSnapshot.competitor_id.in_(competitor_ids))
    products_with_price_history = int(db.execute(priced_q).scalar_one() or 0)

    cat_q = select(func.count(NormalizedProduct.id)).where(
        NormalizedProduct.organization_id == organization_id,
        NormalizedProduct.product_category.is_not(None),
        NormalizedProduct.product_category != "",
    )
    if competitor_ids:
        cat_q = cat_q.where(NormalizedProduct.competitor_id.in_(competitor_ids))
    products_with_category = int(db.execute(cat_q).scalar_one() or 0)

    review_obs = int(
        db.execute(
            select(func.count(RawObservation.id))
            .join(DataSource, DataSource.id == RawObservation.source_id)
            .where(
                RawObservation.organization_id == organization_id,
                RawObservation.extraction_status == "succeeded",
                DataSource.source_type == "public_review_platform",
            )
        ).scalar_one()
        or 0
    )
    ad_obs = int(
        db.execute(
            select(func.count(RawObservation.id))
            .join(DataSource, DataSource.id == RawObservation.source_id)
            .where(
                RawObservation.organization_id == organization_id,
                RawObservation.extraction_status == "succeeded",
                DataSource.source_type == "public_advertising_library",
            )
        ).scalar_one()
        or 0
    )
    supplier_obs = int(
        db.execute(
            select(func.count(RawObservation.id))
            .join(DataSource, DataSource.id == RawObservation.source_id)
            .where(
                RawObservation.organization_id == organization_id,
                RawObservation.extraction_status == "succeeded",
                DataSource.source_type == "supplier_directory",
            )
        ).scalar_one()
        or 0
    )
    collection_failures = int(
        db.execute(
            select(func.count(CollectionJob.id)).where(
                CollectionJob.organization_id == organization_id,
                CollectionJob.status == "failed",
                CollectionJob.created_at >= period_start,
            )
        ).scalar_one()
        or 0
    )

    missing: list[str] = []
    if review_obs < settings.intelligence_min_review_sample_size:
        missing.append("customer_sentiment_reviews")
    if ad_obs == 0:
        missing.append("public_advertising_library")
    if supplier_obs == 0:
        missing.append("supplier_directory")
    if products_with_price_history == 0:
        missing.append("price_history")

    return DataCoverageSummary(
        monitored_competitors=monitored_competitors,
        approved_sources=approved_sources,
        valid_observations=valid_observations,
        products_observed=products_observed,
        products_with_price_history=products_with_price_history,
        products_with_category=products_with_category,
        review_observations=review_obs,
        advertising_observations=ad_obs,
        supplier_observations=supplier_obs,
        collection_failures=collection_failures,
        missing_evidence_categories=missing,
        scope_disclaimer=(
            "All metrics and insights reflect only authorized observations from monitored "
            "competitors during the selected analysis period, not the entire addressable market."
        ),
    )


def assess_evidence_support_level(
    *,
    observation_count: int,
    competitor_count: int = 1,
    has_verified_price_or_change: bool = False,
) -> str:
    """Deterministic evidence-based confidence framework (never LLM self-reported, M05.55)."""
    if observation_count <= 0:
        return "insufficient_evidence"
    if observation_count >= 5 and competitor_count >= 2 and has_verified_price_or_change:
        return "high_evidence_support"
    if observation_count >= 2 or has_verified_price_or_change:
        return "moderate_evidence_support"
    return "limited_evidence_support"


def compute_opportunity_score(
    assessment: OpportunityDimensionAssessment,
) -> tuple[int, str, dict[str, Any]]:
    """Deterministic 6-dimension opportunity scorer (25+20+20+15+10+10 = 100, M05.33-34)."""
    total = (
        assessment.pain_point_evidence
        + assessment.competitor_market_gap
        + assessment.repeated_demand_signals
        + assessment.product_differentiation_potential
        + assessment.market_relevance
        + assessment.supporting_evidence_quality
    )
    if total >= 85:
        classification = "high_priority_opportunity"
    elif total >= 70:
        classification = "promising_opportunity"
    elif total >= 50:
        classification = "exploratory_opportunity"
    else:
        classification = "weakly_supported_opportunity"

    breakdown = {
        "pain_point_evidence": {"points": assessment.pain_point_evidence, "max": 25},
        "competitor_market_gap": {"points": assessment.competitor_market_gap, "max": 20},
        "repeated_demand_signals": {"points": assessment.repeated_demand_signals, "max": 20},
        "product_differentiation_potential": {
            "points": assessment.product_differentiation_potential,
            "max": 15,
        },
        "market_relevance": {"points": assessment.market_relevance, "max": 10},
        "supporting_evidence_quality": {
            "points": assessment.supporting_evidence_quality,
            "max": 10,
        },
    }
    return total, classification, breakdown


def classify_product_comparability(prod_a: NormalizedProduct, prod_b: NormalizedProduct) -> str:
    """Deterministic comparable product matcher guarding against comparing unrelated products (M05.18)."""
    if prod_a.entity_type != prod_b.entity_type:
        return "not_comparable"
    if prod_a.currency and prod_b.currency and prod_a.currency.upper() != prod_b.currency.upper():
        return "not_comparable"

    cat_a = (prod_a.product_category or "").strip().lower()
    cat_b = (prod_b.product_category or "").strip().lower()
    tokens_a = {t for t in prod_a.normalized_product_name.split() if len(t) > 2}
    tokens_b = {t for t in prod_b.normalized_product_name.split() if len(t) > 2}
    overlap = len(tokens_a & tokens_b)

    if cat_a and cat_b and cat_a == cat_b and overlap >= 1:
        return "high_comparability"
    if overlap >= 2:
        return "high_comparability"
    if (cat_a and cat_b and cat_a == cat_b) or overlap == 1:
        return "medium_comparability"
    return "low_comparability"


def filter_hallucinated_ids(returned_ids: list[str], valid_ids: set[str]) -> tuple[list[str], bool]:
    """Strip any AI-returned ID that does not exist in the workspace's validated evidence (M05.52)."""
    clean = [i for i in returned_ids if i in valid_ids]
    had_invalid = len(clean) != len(returned_ids)
    return clean, had_invalid


def compute_canonical_fingerprint(*parts: object) -> str:
    raw = json.dumps([str(p) for p in parts], sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
