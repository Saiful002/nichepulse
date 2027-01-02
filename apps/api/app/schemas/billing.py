"""Pydantic v2 schemas for SignalIntel Milestone 07 Subscription, Billing & Monetization."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

BillingInterval = Literal["monthly", "annual", "custom"]
PlanStatus = Literal["draft", "active", "hidden", "archived"]


class CheckoutCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_code: str = Field(..., min_length=2, max_length=48)
    billing_interval: BillingInterval = "monthly"


class PlanChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_plan_code: str = Field(..., min_length=2, max_length=48)
    billing_interval: BillingInterval = "monthly"
    confirm: bool = False


class CancelSubscriptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    at_period_end: bool = True
    reason: str | None = Field(default=None, max_length=500)


class TrialStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_code: str = Field(default="basic", min_length=2, max_length=48)


class AdminPlanCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(..., min_length=2, max_length=48)
    name: str = Field(..., min_length=2, max_length=120)
    description: str = Field(default="", max_length=1000)
    status: PlanStatus = "draft"
    display_order: int = Field(default=10, ge=1, le=100)
    amount_minor: int = Field(..., ge=0, le=10_000_000)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    entitlement_configuration: dict[str, Any] = Field(default_factory=dict)


class AdminPlanUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    status: PlanStatus | None = None
    display_order: int | None = Field(default=None, ge=1, le=100)


class AdminPlanVersionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entitlement_configuration: dict[str, Any]
    amount_minor: int = Field(..., ge=0, le=10_000_000)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    billing_interval: BillingInterval = "monthly"
    provider_product_id: str = Field(default="", max_length=160)
    provider_price_id: str = Field(default="", max_length=160)


class AdminEntitlementOverrideRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_id: uuid.UUID
    feature_key: str = Field(..., min_length=2, max_length=80)
    override_value: dict[str, Any]
    reason: str = Field(..., min_length=3, max_length=500)
    expires_at: datetime | None = None
