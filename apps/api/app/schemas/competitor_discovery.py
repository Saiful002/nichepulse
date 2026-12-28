"""Pydantic v2 schemas for AI-Powered Automatic Competitor Discovery (M03 Extension)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AdditionMethod = Literal["manual", "ai_discovery"]
DiscoveryJobStatus = Literal[
    "queued",
    "running",
    "completed",
    "completed_with_partial_results",
    "failed",
    "cancelled",
]
DiscoveryStage = Literal[
    "validating_configuration",
    "analyzing_website",
    "understanding_business",
    "researching_market",
    "discovering_competitors",
    "validating_candidates",
    "calculating_relevance",
    "filtering_duplicates",
    "adding_competitors",
    "finalizing_results",
]
RelevanceClassification = Literal[
    "highly_relevant",
    "strong_competitor",
    "potential_competitor",
    "low_relevance",
]
CandidateSelectionStatus = Literal[
    "discovered",
    "validated",
    "selected",
    "added",
    "duplicate",
    "rejected",
    "insufficient_evidence",
    "below_threshold",
    "capacity_exceeded",
]


# --- Gemini Structured Output Schemas (M03E.15, M03E.54) ---


class TargetAudienceProfile(BaseModel):
    description: str = Field(default="unknown", max_length=1000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)


class ObservedPriceRange(BaseModel):
    minimum: float | None = None
    maximum: float | None = None
    currency: str | None = Field(default=None, max_length=8)


class BusinessUnderstandingOutput(BaseModel):
    business_name: str = Field(..., min_length=1, max_length=200)
    website_url: str | None = Field(default=None, max_length=512)
    industry: str = Field(default="unknown", max_length=160)
    sub_industry: str | None = Field(default=None, max_length=160)
    niches: list[str] = Field(default_factory=list, max_length=15)
    business_model: str = Field(default="unknown", max_length=80)
    product_categories: list[str] = Field(default_factory=list, max_length=25)
    services: list[str] = Field(default_factory=list, max_length=25)
    target_audience: TargetAudienceProfile = Field(default_factory=TargetAudienceProfile)
    price_positioning: str = Field(default="unknown", max_length=64)
    observed_price_range: ObservedPriceRange = Field(default_factory=ObservedPriceRange)
    target_markets: list[str] = Field(default_factory=list, max_length=20)
    brand_positioning: str = Field(default="unknown", max_length=1000)
    unique_selling_points: list[str] = Field(default_factory=list, max_length=15)
    competitor_discovery_keywords: list[str] = Field(default_factory=list, max_length=20)
    evidence_ids: list[str] = Field(default_factory=list, max_length=30)
    limitations: list[str] = Field(default_factory=list, max_length=15)


class SearchPlanOutput(BaseModel):
    queries: list[str] = Field(default_factory=list, max_length=12)
    rationale: str = Field(default="", max_length=1000)


class ResearchedCandidateItem(BaseModel):
    brand_name: str = Field(..., min_length=1, max_length=160)
    official_website_url: str | None = Field(default=None, max_length=512)
    business_description: str = Field(default="", max_length=1000)
    primary_industry: str | None = Field(default=None, max_length=120)
    primary_niche: str | None = Field(default=None, max_length=120)
    target_markets: list[str] = Field(default_factory=list, max_length=20)
    market_evidence_summary: str = Field(default="", max_length=800)
    business_model: str | None = Field(default=None, max_length=64)
    product_categories: list[str] = Field(default_factory=list, max_length=20)
    price_positioning: str | None = Field(default=None, max_length=64)
    competitor_type: Literal["direct", "indirect", "aspirational", "emerging", "substitute"] = (
        "direct"
    )
    supporting_source_urls: list[str] = Field(default_factory=list, max_length=10)
    short_reason: str = Field(default="", max_length=800)


class CompetitorResearchOutput(BaseModel):
    candidates: list[ResearchedCandidateItem] = Field(default_factory=list, max_length=30)
    limitations: list[str] = Field(default_factory=list, max_length=15)


class RelevanceDimensionScore(BaseModel):
    points: int = Field(..., ge=0, le=30)
    explanation: str = Field(default="", max_length=600)
    evidence_ids: list[str] = Field(default_factory=list, max_length=15)
    missing_information: str | None = Field(default=None, max_length=400)


class CandidateRelevanceEvaluation(BaseModel):
    brand_name: str = Field(..., min_length=1, max_length=160)
    product_similarity: RelevanceDimensionScore
    market_overlap: RelevanceDimensionScore
    audience_similarity: RelevanceDimensionScore
    price_similarity: RelevanceDimensionScore
    business_model_similarity: RelevanceDimensionScore
    niche_similarity: RelevanceDimensionScore
    summary_reason: str = Field(default="", max_length=1000)
    limitations: list[str] = Field(default_factory=list, max_length=10)


class BatchRelevanceEvaluationOutput(BaseModel):
    evaluations: list[CandidateRelevanceEvaluation] = Field(default_factory=list, max_length=30)


# --- Public API Request & Response Schemas (M03E.35 - M03E.41) ---


class DiscoveryAvailabilityResponse(BaseModel):
    enabled: bool
    max_total_competitors: int
    max_auto_competitors: int
    active_total_competitors: int
    active_manual_competitors: int
    active_auto_competitors: int
    available_total_slots: int
    available_auto_slots: int
    business_profile_ready: bool
    discovery_job_running: bool
    active_job_id: uuid.UUID | None = None
    can_start_discovery: bool
    blocking_reasons: list[str] = Field(default_factory=list)


class DiscoveryJobCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_market_id: uuid.UUID | None = None
    requested_competitor_count: int = Field(default=5, ge=1, le=5)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=128)


class DiscoveryJobAcceptedResponse(BaseModel):
    job_id: uuid.UUID
    status: str
    requested_competitor_count: int
    effective_competitor_limit: int


class DiscoveryJobStatusResponse(BaseModel):
    job_id: uuid.UUID
    organization_market_id: uuid.UUID
    market_country_code: str | None = None
    status: str
    current_stage: str
    progress_percentage: int
    requested_competitor_count: int
    effective_competitor_limit: int
    candidate_count: int
    validated_candidate_count: int
    added_competitor_count: int
    skipped_candidate_count: int
    model_name: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class DiscoveryEvidenceResponse(BaseModel):
    id: uuid.UUID
    source_url: str
    source_title: str
    evidence_type: str
    supported_claim: str
    short_evidence_summary: str
    retrieval_method: str
    observed_at: datetime
    validation_status: str


class DiscoveryCandidateResponse(BaseModel):
    id: uuid.UUID
    existing_brand_id: uuid.UUID | None = None
    brand_name: str
    official_website_url: str | None = None
    normalized_domain: str | None = None
    business_description: str
    competitor_type: str
    relevance_score: int | None = None
    relevance_classification: str | None = None
    score_breakdown: dict = Field(default_factory=dict)
    discovery_reason: str
    validation_status: str
    selection_status: str
    rejection_reason: str | None = None
    rank: int | None = None
    evidence: list[DiscoveryEvidenceResponse] = Field(default_factory=list)


class DiscoveryJobResultsResponse(BaseModel):
    job: DiscoveryJobStatusResponse
    business_analysis_summary: dict = Field(default_factory=dict)
    selected_market: dict = Field(default_factory=dict)
    added_competitors: list[DiscoveryCandidateResponse] = Field(default_factory=list)
    skipped_competitors: list[DiscoveryCandidateResponse] = Field(default_factory=list)
    research_limitations: list[str] = Field(default_factory=list)


class CompetitorDiscoveryDetailsResponse(BaseModel):
    competitor_id: uuid.UUID
    addition_method: str
    discovery_job_id: uuid.UUID | None = None
    relevance_score: int | None = None
    relevance_classification: str | None = None
    score_breakdown: dict = Field(default_factory=dict)
    discovery_reason: str | None = None
    supporting_evidence: list[DiscoveryEvidenceResponse] = Field(default_factory=list)
    discovered_at: datetime | None = None
    selected_market: dict = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
