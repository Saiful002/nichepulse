"""Pydantic v2 schemas for SignalIntel Milestone 04 Data Collection & Intelligence Engine."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

EntityType = Literal["product", "service"]
AvailabilityStatus = Literal["in_stock", "out_of_stock", "preorder", "discontinued", "unknown"]
CollectionJobType = Literal["manual", "scheduled"]
CollectionJobStatus = Literal[
    "queued",
    "running",
    "completed",
    "completed_with_warnings",
    "failed",
    "cancelled",
]
DataQualityStatus = Literal["verified", "valid", "partial", "unverified", "stale", "rejected"]
ChangeEventType = Literal[
    "product_discovered",
    "product_removed_confirmed",
    "product_updated",
    "price_increased",
    "price_decreased",
    "discount_started",
    "discount_ended",
    "availability_changed",
    "promotion_detected",
    "promotion_changed",
    "page_content_changed",
]


# --- Adapter Output Contracts (M04.03) ---


class AdapterResource(BaseModel):
    url: str
    resource_type: str = "webpage"
    discovered_from: str | None = None


class ExtractedVariantItem(BaseModel):
    external_variant_id: str | None = None
    variant_name: str = Field(..., min_length=1, max_length=200)
    sku: str | None = Field(default=None, max_length=120)
    current_price: Decimal | None = None
    currency: str | None = Field(default=None, max_length=3)
    availability_status: AvailabilityStatus = "unknown"
    attributes: dict[str, Any] = Field(default_factory=dict)


class ExtractedProductOrService(BaseModel):
    entity_type: EntityType = "product"
    external_product_id: str | None = Field(default=None, max_length=160)
    product_name: str = Field(..., min_length=1, max_length=240)
    product_url: str = Field(..., max_length=1024)
    product_category: str | None = Field(default=None, max_length=160)
    brand_name: str | None = Field(default=None, max_length=160)
    description: str = Field(default="", max_length=4000)
    sku: str | None = Field(default=None, max_length=120)
    image_url: str | None = Field(default=None, max_length=1024)
    availability_status: AvailabilityStatus = "unknown"
    current_price: Decimal | None = None
    original_price: Decimal | None = None
    currency: str | None = Field(default=None, max_length=3)
    is_on_sale: bool = False
    promo_text: str | None = Field(default=None, max_length=512)
    variants: list[ExtractedVariantItem] = Field(default_factory=list)


class AdapterObservationOutput(BaseModel):
    resource_url: str
    resource_type: str = "webpage"
    adapter_name: str
    retrieved_at: datetime
    http_status: int | None = None
    content_type: str | None = None
    etag: str | None = None
    last_modified: str | None = None
    not_modified: bool = False
    page_title: str = ""
    meta_description: str = ""
    headings: list[str] = Field(default_factory=list)
    clean_text_excerpt: str = ""
    content_hash: str
    products: list[ExtractedProductOrService] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    extraction_status: str = "succeeded"
    error_code: str | None = None


# --- Gemini Intelligence Output Schema (M04.36) ---


class ChangeIntelligenceOutput(BaseModel):
    event_type: str = Field(..., max_length=64)
    business_interpretation: str = Field(..., min_length=5, max_length=1200)
    potential_market_implication: str = Field(..., min_length=5, max_length=1200)
    supporting_observation_ids: list[str] = Field(default_factory=list, max_length=20)
    limitations: list[str] = Field(default_factory=list, max_length=10)
    requires_human_review: bool = False


# --- Public Collection REST API Schemas (M04.43 - M04.49) ---


class CollectionSourceRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    competitor_id: uuid.UUID
    source_name: str = Field(..., min_length=2, max_length=160)
    source_url: str = Field(..., min_length=8, max_length=1024)
    source_type: str = Field(default="ecommerce_catalog", max_length=48)
    desired_frequency: Literal["daily", "weekly", "manual"] = "daily"
    organization_market_id: uuid.UUID | None = None


class CollectionSourceUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_enabled: bool | None = None
    desired_frequency: Literal["daily", "weekly", "manual"] | None = None


class CollectionJobCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    competitor_id: uuid.UUID
    source_id: uuid.UUID
    job_type: CollectionJobType = "manual"


class CollectionJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    competitor_id: uuid.UUID
    competitor_name: str | None = None
    source_id: uuid.UUID
    source_name: str | None = None
    source_domain: str | None = None
    job_type: str
    status: str
    current_stage: str
    progress_percentage: int
    pages_discovered: int
    pages_processed: int
    failed_resources: int
    observations_created: int
    changes_detected: int
    retry_count: int
    error_code: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class NormalizedProductResponse(BaseModel):
    id: uuid.UUID
    competitor_id: uuid.UUID
    competitor_name: str | None = None
    source_id: uuid.UUID
    entity_type: str
    product_name: str
    product_url: str
    product_category: str | None = None
    brand_name: str | None = None
    description: str
    sku: str | None = None
    image_url: str | None = None
    availability_status: str
    current_price: Decimal | None = None
    previous_price: Decimal | None = None
    original_price: Decimal | None = None
    currency: str | None = None
    is_on_sale: bool
    promo_text: str | None = None
    is_removed: bool
    data_quality_status: str
    is_stale: bool = False
    first_observed_at: datetime
    last_observed_at: datetime


class PriceSnapshotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    variant_id: uuid.UUID | None = None
    observation_id: uuid.UUID
    original_price: Decimal | None = None
    current_price: Decimal | None = None
    currency: str
    discount_percentage: Decimal | None = None
    is_on_sale: bool
    availability_status: str
    observed_at: datetime


class DetectedChangeResponse(BaseModel):
    id: uuid.UUID
    competitor_id: uuid.UUID
    competitor_name: str | None = None
    source_id: uuid.UUID
    collection_job_id: uuid.UUID
    product_id: uuid.UUID | None = None
    product_name: str | None = None
    event_type: str
    resource_url: str
    previous_value: dict[str, Any]
    current_value: dict[str, Any]
    change_summary: str
    observed_at: datetime
    detected_at: datetime
    previous_observation_id: uuid.UUID | None = None
    current_observation_id: uuid.UUID | None = None
    verification_status: str
    intelligence: dict[str, Any] | None = None
