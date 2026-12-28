"""Pydantic schemas for Business Profiles, Own Brands, Markets, and Competitors."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

BusinessModelType = Literal[
    "dtc_ecommerce",
    "retail",
    "wholesale",
    "b2b",
    "marketplace_seller",
    "service_based",
    "other",
]

CompetitorType = Literal["direct", "indirect", "aspirational", "emerging", "substitute"]
PriorityLevel = Literal["high", "medium", "low"]
TrackingStatus = Literal["pending_review", "configured", "paused", "archived"]


class BusinessProfileUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    business_name: str = Field(..., min_length=2, max_length=160)
    business_description: str = Field(default="", max_length=3000)
    website_url: str | None = Field(default=None, max_length=512)
    primary_industry_id: uuid.UUID | None = None
    business_model: BusinessModelType = "dtc_ecommerce"
    company_size_range: str = Field(default="1-10", min_length=1, max_length=40)
    revenue_range: str | None = Field(default=None, max_length=64)
    primary_market_country_code: str = Field(default="US", min_length=2, max_length=2)
    target_customer_description: str = Field(default="", max_length=2000)
    primary_business_goal: str = Field(default="monitor_competitors", min_length=2, max_length=120)
    business_objectives: list[str] = Field(default_factory=list, max_length=12)


class BusinessProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    business_name: str
    business_description: str
    website_url: str | None = None
    primary_industry_id: uuid.UUID | None = None
    business_model: str
    company_size_range: str
    revenue_range: str | None = None
    primary_market_country_code: str
    target_customer_description: str
    primary_business_goal: str
    business_objectives_json: list[str]
    onboarding_status: str
    created_at: datetime
    updated_at: datetime


class BusinessProfileCompletenessResponse(BaseModel):
    completion_percentage: int
    is_complete: bool
    missing_fields: list[str]


class OrganizationBrandCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brand_name: str = Field(..., min_length=2, max_length=160)
    website_url: str | None = Field(default=None, max_length=512)
    brand_id: uuid.UUID | None = None
    is_primary: bool = False
    request_global_review: bool = False


class OrganizationBrandUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brand_name: str | None = Field(default=None, min_length=2, max_length=160)
    website_url: str | None = Field(default=None, max_length=512)
    brand_id: uuid.UUID | None = None


class OrganizationBrandResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    brand_id: uuid.UUID | None = None
    brand_name: str
    website_url: str | None = None
    association_status: str
    is_primary: bool
    created_at: datetime
    updated_at: datetime


class OrganizationMarketCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    country_code: str = Field(..., min_length=2, max_length=2)
    region_code: str | None = Field(default=None, max_length=32)
    language_code: str = Field(default="en-US", min_length=2, max_length=16)
    currency_code: str = Field(default="USD", min_length=3, max_length=3)
    timezone: str = Field(default="America/New_York", min_length=2, max_length=64)
    is_primary: bool = False


class OrganizationMarketUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    region_code: str | None = Field(default=None, max_length=32)
    language_code: str | None = Field(default=None, min_length=2, max_length=16)
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    timezone: str | None = Field(default=None, min_length=2, max_length=64)


class OrganizationMarketResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    country_code: str
    region_code: str | None = None
    language_code: str
    currency_code: str
    timezone: str
    is_primary: bool
    status: str
    created_at: datetime
    updated_at: datetime


class CompetitorCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brand_id: uuid.UUID | None = None
    custom_brand_name: str | None = Field(default=None, min_length=2, max_length=160)
    custom_website_url: str | None = Field(default=None, max_length=512)
    organization_market_id: uuid.UUID
    competitor_type: CompetitorType = "direct"
    priority: PriorityLevel = "medium"
    private_notes: str = Field(default="", max_length=4000)


class CompetitorUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    custom_brand_name: str | None = Field(default=None, min_length=2, max_length=160)
    custom_website_url: str | None = Field(default=None, max_length=512)
    organization_market_id: uuid.UUID | None = None
    competitor_type: CompetitorType | None = None
    priority: PriorityLevel | None = None
    private_notes: str | None = Field(default=None, max_length=4000)


class CompetitorResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    brand_id: uuid.UUID | None = None
    brand_name: str
    website_url: str | None = None
    primary_domain: str | None = None
    organization_market_id: uuid.UUID
    market_country_code: str | None = None
    competitor_type: str
    priority: str
    tracking_status: str
    private_notes: str
    addition_method: str = "manual"
    discovery_job_id: uuid.UUID | None = None
    discovery_candidate_id: uuid.UUID | None = None
    relevance_score: int | None = None
    relevance_classification: str | None = None
    discovery_reason: str | None = None
    discovered_at: datetime | None = None
    configured_source_count: int = 0
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None = None
