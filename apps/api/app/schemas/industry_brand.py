"""Pydantic schemas for Industries and Global Brand Directory."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class IndustryCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parent_id: uuid.UUID | None = None
    name: str = Field(..., min_length=2, max_length=160)
    description: str = Field(default="", max_length=2000)
    sort_order: int = Field(default=0, ge=0, le=10000)


class IndustryUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parent_id: uuid.UUID | None = None
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    sort_order: int | None = Field(default=None, ge=0, le=10000)
    status: Literal["active", "archived"] | None = None


class IndustryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    parent_id: uuid.UUID | None = None
    name: str
    slug: str
    description: str
    hierarchy_level: int
    status: str
    sort_order: int
    created_at: datetime
    updated_at: datetime


class IndustryTreeNode(IndustryResponse):
    children: list["IndustryTreeNode"] = Field(default_factory=list)


class BrandAliasCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alias: str = Field(..., min_length=1, max_length=160)
    alias_type: Literal["alternative", "former", "common_spelling", "regional"] = "alternative"


class BrandDomainCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    domain: str = Field(..., min_length=3, max_length=255)
    domain_type: Literal[
        "official_website", "regional_website", "ecommerce_storefront", "other"
    ] = "official_website"
    market_country_code: str | None = Field(default=None, min_length=2, max_length=2)
    is_primary: bool = False


class BrandCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=2, max_length=160)
    description: str = Field(default="", max_length=3000)
    official_website_url: str | None = Field(default=None, max_length=512)
    headquarters_country_code: str | None = Field(default=None, min_length=2, max_length=2)
    logo_url: str | None = Field(default=None, max_length=512)
    status: Literal["pending", "approved", "rejected", "archived"] = "pending"
    verification_status: Literal["unverified", "verified"] = "unverified"
    industry_ids: list[uuid.UUID] = Field(default_factory=list)
    aliases: list[BrandAliasCreate] = Field(default_factory=list)
    domains: list[BrandDomainCreate] = Field(default_factory=list)


class BrandUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=3000)
    official_website_url: str | None = Field(default=None, max_length=512)
    headquarters_country_code: str | None = Field(default=None, min_length=2, max_length=2)
    logo_url: str | None = Field(default=None, max_length=512)
    status: Literal["pending", "approved", "rejected", "archived"] | None = None
    verification_status: Literal["unverified", "verified"] | None = None
    industry_ids: list[uuid.UUID] | None = None


class BrandResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    description: str
    official_website_url: str | None = None
    primary_domain: str | None = None
    headquarters_country_code: str | None = None
    logo_url: str | None = None
    status: str
    verification_status: str
    merged_into_brand_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime
    aliases: list[str] = Field(default_factory=list)
    domains: list[str] = Field(default_factory=list)
    industry_ids: list[uuid.UUID] = Field(default_factory=list)


class BrandMergeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_brand_id: uuid.UUID


class BrandMergePreviewResponse(BaseModel):
    source_brand_id: uuid.UUID
    target_brand_id: uuid.UUID
    affected_competitors: int
    conflicting_competitors: int
    affected_data_sources: int
    affected_org_brands: int
    can_merge: bool
    blockers: list[str] = Field(default_factory=list)
