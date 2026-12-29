"""Unit tests for SignalIntel Milestone 05 deterministic evidence, scoring, and prompt rules."""

from types import SimpleNamespace

from app.schemas.intelligence import OpportunityDimensionAssessment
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
    MARKET_TREND_PROMPT,
    STRATEGIC_RECOMMENDATION_PROMPT,
)


def test_opportunity_scoring_bounds_and_classification() -> None:
    high_score, high_cls, breakdown = compute_opportunity_score(
        OpportunityDimensionAssessment(
            pain_point_evidence=24,
            competitor_market_gap=18,
            repeated_demand_signals=18,
            product_differentiation_potential=14,
            market_relevance=9,
            supporting_evidence_quality=9,
        )
    )
    assert high_score == 92
    assert high_cls == "high_priority_opportunity"
    assert breakdown["pain_point_evidence"]["max"] == 25

    promising_score, promising_cls, _ = compute_opportunity_score(
        OpportunityDimensionAssessment(
            pain_point_evidence=18,
            competitor_market_gap=15,
            repeated_demand_signals=15,
            product_differentiation_potential=11,
            market_relevance=8,
            supporting_evidence_quality=7,
        )
    )
    assert promising_score == 74
    assert promising_cls == "promising_opportunity"

    weak_score, weak_cls, _ = compute_opportunity_score(
        OpportunityDimensionAssessment(
            pain_point_evidence=5,
            competitor_market_gap=5,
            repeated_demand_signals=5,
            product_differentiation_potential=4,
            market_relevance=4,
            supporting_evidence_quality=3,
        )
    )
    assert weak_score == 26
    assert weak_cls == "weakly_supported_opportunity"


def test_evidence_support_level_thresholds() -> None:
    assert assess_evidence_support_level(observation_count=0) == "insufficient_evidence"
    assert assess_evidence_support_level(observation_count=1) == "limited_evidence_support"
    assert assess_evidence_support_level(observation_count=3) == "moderate_evidence_support"
    assert (
        assess_evidence_support_level(
            observation_count=6, competitor_count=2, has_verified_price_or_change=True
        )
        == "high_evidence_support"
    )


def test_product_comparability_classification() -> None:
    p1 = SimpleNamespace(
        entity_type="product",
        currency="USD",
        product_category="Serums",
        normalized_product_name="vitamin c brightening serum",
    )
    p2 = SimpleNamespace(
        entity_type="product",
        currency="USD",
        product_category="Serums",
        normalized_product_name="vitamin c glow serum",
    )
    p3 = SimpleNamespace(
        entity_type="product",
        currency="EUR",
        product_category="Serums",
        normalized_product_name="vitamin c glow serum",
    )
    assert classify_product_comparability(p1, p2) == "high_comparability"
    assert classify_product_comparability(p1, p3) == "not_comparable"


def test_hallucinated_id_filtering_and_fingerprint_determinism() -> None:
    allowed = {"id-1", "id-2"}
    clean, had_invalid = filter_hallucinated_ids(["id-1", "fake-id", "id-2"], allowed)
    assert clean == ["id-1", "id-2"]
    assert had_invalid is True

    fp1 = compute_canonical_fingerprint("pricing", "comp-1", "USD")
    fp2 = compute_canonical_fingerprint("pricing", "comp-1", "USD")
    fp3 = compute_canonical_fingerprint("pricing", "comp-2", "USD")
    assert fp1 == fp2
    assert fp1 != fp3


def test_prompt_injection_delimiters_and_version() -> None:
    assert M05_PROMPT_VERSION.startswith("2026-")
    assert len(ALL_M05_PROMPTS) == 10
    assert "<UNTRUSTED_EVIDENCE_DATA>" in MARKET_TREND_PROMPT
    assert "NEVER invent" in STRATEGIC_RECOMMENDATION_PROMPT
