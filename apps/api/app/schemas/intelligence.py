"""Pydantic v2 schemas for SignalIntel Milestone 05 Market Intelligence & Insights Engine."""

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ALL_INTELLIGENCE_CATEGORIES = (
    "market_trend",
    "pricing",
    "product_launch",
    "customer_sentiment",
    "customer_complaint",
    "product_opportunity",
    "advertising",
    "supplier",
    "competitor_strategy",
    "strategic_recommendation",
)

IntelligenceCategoryType = Literal[
    "market_trend",
    "pricing",
    "product_launch",
    "customer_sentiment",
    "customer_complaint",
    "product_opportunity",
    "advertising",
    "supplier",
    "competitor_strategy",
    "strategic_recommendation",
]

RunType = Literal[
    "full_analysis",
    "category_analysis",
    "competitor_analysis",
    "market_analysis",
    "manual_analysis",
    "scheduled_analysis",
]

PriorityType = Literal["critical", "high", "medium", "low", "informational"]
EvidenceSupportLevel = Literal[
    "high_evidence_support",
    "moderate_evidence_support",
    "limited_evidence_support",
    "insufficient_evidence",
]
WorkflowStatus = Literal["new", "saved", "in_review", "accepted", "dismissed", "completed"]


# --- Gemini Structured Output Schemas (M05.51) ---


class SemanticInterpretationOutput(BaseModel):
    interpretation: str = Field(..., min_length=5, max_length=1200)
    potential_implication: str = Field(..., min_length=5, max_length=1200)
    supporting_observation_ids: list[str] = Field(default_factory=list, max_length=25)
    limitations: list[str] = Field(default_factory=list, max_length=10)


class OpportunityDimensionAssessment(BaseModel):
    pain_point_evidence: int = Field(..., ge=0, le=25)
    competitor_market_gap: int = Field(..., ge=0, le=20)
    repeated_demand_signals: int = Field(..., ge=0, le=20)
    product_differentiation_potential: int = Field(..., ge=0, le=15)
    market_relevance: int = Field(..., ge=0, le=10)
    supporting_evidence_quality: int = Field(..., ge=0, le=10)


class RecommendationItemAI(BaseModel):
    title: str = Field(..., min_length=4, max_length=220)
    description: str = Field(..., min_length=10, max_length=1500)
    recommendation_category: Literal[
        "product_development",
        "product_improvement",
        "pricing_review",
        "packaging_improvement",
        "marketing_positioning",
        "promotional_strategy",
        "market_expansion_research",
        "customer_experience_improvement",
        "supplier_research",
        "competitor_monitoring",
    ] = "competitor_monitoring"
    suggested_actions: list[str] = Field(default_factory=list, max_length=6)
    potential_risks: list[str] = Field(default_factory=list, max_length=6)
    supporting_insight_ids: list[str] = Field(default_factory=list, max_length=15)
    limitations: list[str] = Field(default_factory=list, max_length=8)


class RecommendationBatchAI(BaseModel):
    recommendations: list[RecommendationItemAI] = Field(default_factory=list, max_length=6)


# --- Public REST API Request / Response Schemas (M05.81 - M05.92) ---


class AnalysisPeriodInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: date | None = None
    end: date | None = None


class IntelligenceRunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_type: RunType = "full_analysis"
    market_id: uuid.UUID | None = None
    analysis_period: AnalysisPeriodInput | None = None
    competitor_ids: list[uuid.UUID] = Field(default_factory=list, max_length=25)
    categories: list[IntelligenceCategoryType] = Field(
        default_factory=lambda: [
            "market_trend",
            "pricing",
            "product_launch",
            "customer_sentiment",
            "product_opportunity",
            "advertising",
            "supplier",
            "competitor_strategy",
            "strategic_recommendation",
        ]
    )


class WorkflowStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: WorkflowStatus


class IntelligenceRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    market_id: uuid.UUID | None = None
    run_type: str
    analysis_period_start: datetime
    analysis_period_end: datetime
    selected_categories: list[str] = Field(default_factory=list)
    data_coverage: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    status: str
    current_stage: str
    progress_percentage: int
    evidence_count: int
    insight_count: int
    recommendation_count: int
    gemini_requests_used: int
    model_name: str | None = None
    prompt_version: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class InsightEvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    observation_id: uuid.UUID | None = None
    detected_change_id: uuid.UUID | None = None
    source_id: uuid.UUID | None = None
    source_url: str
    evidence_type: str
    supported_claim: str
    evidence_summary: str
    observed_at: datetime


class IntelligenceInsightResponse(BaseModel):
    id: uuid.UUID
    intelligence_run_id: uuid.UUID
    market_id: uuid.UUID | None = None
    competitor_id: uuid.UUID | None = None
    competitor_name: str | None = None
    product_id: uuid.UUID | None = None
    product_name: str | None = None
    insight_category: str
    version: int
    insight_title: str
    insight_summary: str
    insight_details: dict[str, Any]
    priority: str
    evidence_support_level: str
    relevance_score: int
    analysis_period_start: datetime
    analysis_period_end: datetime
    validation_status: str
    first_generated_at: datetime
    last_updated_at: datetime
    evidence: list[InsightEvidenceResponse] = Field(default_factory=list)
