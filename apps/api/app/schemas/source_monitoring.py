"""Pydantic schemas for Data Sources, Policies, Subscriptions, Monitoring, Contract & Onboarding."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SourceType = Literal[
    "official_website",
    "ecommerce_catalog",
    "product_page",
    "pricing_page",
    "blog",
    "press_release",
    "public_review_platform",
    "public_ad_library",
    "social_media_profile",
    "industry_publication",
    "supplier_directory",
    "official_api",
    "rss_feed",
    "authorized_upload",
    "other",
]

CollectionMethod = Literal[
    "official_api",
    "licensed_feed",
    "authorized_http",
    "rss",
    "manual_upload",
    "manual_research",
    "not_configured",
]

AccessPolicyStatus = Literal[
    "unknown",
    "pending_review",
    "allowed_with_conditions",
    "allowed",
    "restricted",
    "prohibited",
]

RobotsStatus = Literal["unknown", "not_applicable", "reviewed", "restricted"]
ReuseScope = Literal[
    "global_reuse_permitted", "tenant_specific_only", "no_redistribution", "unknown"
]
DesiredFrequency = Literal["daily", "weekly", "manual"]
ImportanceLevel = Literal["high", "medium", "low"]


class DataSourceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brand_id: uuid.UUID | None = None
    source_name: str = Field(..., min_length=2, max_length=160)
    source_type: SourceType
    canonical_url: str = Field(..., min_length=8, max_length=1024)
    market_country_code: str | None = Field(default=None, min_length=2, max_length=2)
    language_code: str | None = Field(default=None, max_length=16)
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    collection_method: CollectionMethod = "not_configured"
    verification_status: Literal["unverified", "verified"] = "unverified"
    lifecycle_status: Literal["pending", "approved", "restricted", "archived"] = "pending"


class DataSourceUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_name: str | None = Field(default=None, min_length=2, max_length=160)
    source_type: SourceType | None = None
    collection_method: CollectionMethod | None = None
    verification_status: Literal["unverified", "verified"] | None = None
    lifecycle_status: Literal["pending", "approved", "restricted", "archived"] | None = None


class SourcePolicyCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_policy_status: AccessPolicyStatus
    robots_status: RobotsStatus = "unknown"
    terms_review_status: Literal["unknown", "pending", "approved", "rejected"] = "unknown"
    license_status: Literal[
        "unknown", "permitted_public", "licensed", "restricted", "prohibited"
    ] = "unknown"
    allowed_collection_methods: list[CollectionMethod] = Field(default_factory=list)
    permitted_data_categories: list[str] = Field(default_factory=list)
    reuse_scope: ReuseScope = "unknown"
    policy_reference_url: str | None = Field(default=None, max_length=512)
    review_expires_at: datetime | None = None
    review_notes: str = Field(default="", max_length=4000)


class SourcePolicySummary(BaseModel):
    """Customer-safe policy summary (excludes internal reviewer notes)."""

    policy_version: int
    access_policy_status: str
    robots_status: str
    terms_review_status: str
    license_status: str
    allowed_collection_methods: list[str]
    permitted_data_categories: list[str]
    reuse_scope: str
    reviewed_at: datetime | None = None
    review_expires_at: datetime | None = None


class SourcePolicyAdminResponse(SourcePolicySummary):
    id: uuid.UUID
    data_source_id: uuid.UUID
    policy_reference_url: str | None = None
    reviewed_by_user_id: uuid.UUID | None = None
    review_notes: str
    created_at: datetime


class DataSourceResponse(BaseModel):
    id: uuid.UUID
    brand_id: uuid.UUID | None = None
    source_name: str
    source_type: str
    canonical_url: str
    domain: str
    market_country_code: str | None = None
    language_code: str | None = None
    currency_code: str | None = None
    collection_method: str
    verification_status: str
    lifecycle_status: str
    current_policy: SourcePolicySummary | None = None
    created_at: datetime
    updated_at: datetime


class SourceEligibilityResponse(BaseModel):
    eligible: bool
    reason_code: str
    reason_message: str
    policy_version: int | None = None
    evaluated_at: datetime


class SourceSubscriptionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data_source_id: uuid.UUID
    competitor_id: uuid.UUID | None = None
    organization_market_id: uuid.UUID
    is_enabled: bool = True
    desired_frequency: DesiredFrequency = "weekly"


class SourceSubscriptionUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_enabled: bool | None = None
    desired_frequency: DesiredFrequency | None = None


class SourceSubscriptionResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    competitor_id: uuid.UUID | None = None
    data_source_id: uuid.UUID
    source_name: str
    source_type: str
    domain: str
    collection_method: str
    policy_status: str
    organization_market_id: uuid.UUID
    is_enabled: bool
    desired_frequency: str
    configuration_status: str
    eligible: bool
    created_at: datetime
    updated_at: datetime


class ReviewRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_type: Literal[
        "new_brand",
        "brand_correction",
        "new_data_source",
        "source_policy_review",
        "duplicate_brand_review",
    ]
    target_resource_id: uuid.UUID | None = None
    submitted_payload: dict[str, Any] = Field(default_factory=dict)


class ReviewRequestDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reviewer_notes: str = Field(default="", max_length=2000)


class ReviewRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    requested_by_user_id: uuid.UUID | None = None
    request_type: str
    target_resource_id: uuid.UUID | None = None
    submitted_payload_json: dict[str, Any]
    status: str
    reviewed_by_user_id: uuid.UUID | None = None
    reviewer_notes: str
    resolved_resource_id: uuid.UUID | None = None
    created_at: datetime
    reviewed_at: datetime | None = None
    updated_at: datetime


class IntelligenceCategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    description: str
    category_kind: str
    status: str
    sort_order: int


class MonitoringPreferenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intelligence_category_id: uuid.UUID
    is_enabled: bool = True
    desired_frequency: DesiredFrequency = "weekly"
    importance: ImportanceLevel = "medium"
    notification_preference: Literal["immediate", "daily_digest", "weekly_digest", "none"] = (
        "weekly_digest"
    )


class MonitoringPreferencesPutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferences: list[MonitoringPreferenceItem]


class CompetitorOverrideItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intelligence_category_id: uuid.UUID
    is_enabled: bool = True
    desired_frequency: DesiredFrequency = "weekly"
    importance: ImportanceLevel = "medium"


class CompetitorMonitoringPutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    overrides: list[CompetitorOverrideItem]


class EffectiveMonitoringItem(BaseModel):
    intelligence_category_id: uuid.UUID
    category_code: str
    category_name: str
    category_kind: str
    is_enabled: bool
    desired_frequency: str
    importance: str
    notification_preference: str
    source_of_truth: Literal["workspace_default", "competitor_override"]


# M03.35 — Versioned internal Collection Configuration Contract
class CollectionMarketContract(BaseModel):
    country_code: str
    language_code: str
    currency_code: str
    timezone: str


class CollectionSourceContract(BaseModel):
    source_id: uuid.UUID
    source_type: str
    canonical_url: str
    collection_method: str
    policy_version: int | None = None
    eligible: bool


class CollectionMonitoringContract(BaseModel):
    categories: list[str]
    desired_frequency: str
    priority: str


class CollectionConfigurationContract(BaseModel):
    schema_version: str = "1.0"
    organization_id: uuid.UUID
    competitor_id: uuid.UUID | None = None
    brand_id: uuid.UUID | None = None
    market: CollectionMarketContract
    source: CollectionSourceContract
    monitoring: CollectionMonitoringContract
    configuration_version: int = 1


class ConfigurationReadinessResponse(BaseModel):
    business_onboarding_complete: bool
    collection_config_ready: bool
    live_collection_operational: bool = False
    checks: dict[str, bool]
    summary: dict[str, int]
    missing_items: list[str]


class OnboardingStepUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    next_step: str | None = Field(default=None, max_length=48)


class OnboardingStatusResponse(BaseModel):
    organization_id: uuid.UUID
    current_step: str
    completed_steps: list[str]
    status: str
    configuration_version: int
    completed_at: datetime | None = None
    readiness: ConfigurationReadinessResponse
