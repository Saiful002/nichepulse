"""Pydantic v2 schemas for SignalIntel Milestone 06 Automated Intelligence Reports & Delivery."""

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

ReportType = Literal[
    "weekly_market",
    "monthly_market",
    "custom",
    "competitor",
    "product_opportunity",
    "pricing",
]

TemplateType = Literal[
    "basic",
    "professional",
    "competitor",
    "pricing",
    "product_opportunity",
    "monthly_strategic",
    "custom",
]

ScheduleFrequency = Literal["weekly", "monthly", "custom", "one_time"]
DeliveryMethod = Literal["pdf_attachment", "secure_link", "link_and_pdf"]
PeriodPreset = Literal[
    "previous_7_days",
    "previous_30_days",
    "calendar_week",
    "calendar_month",
    "custom",
]


# --- Gemini Structured Output Schema (M06.23) ---


class ExecutiveKeyFindingAI(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    summary: str = Field(..., min_length=10, max_length=800)
    supporting_insight_ids: list[str] = Field(default_factory=list, max_length=15)
    importance: Literal["critical", "high", "medium", "low"] = "medium"


class ReportExecutiveSummaryOutput(BaseModel):
    headline: str = Field(..., min_length=5, max_length=220)
    overview: str = Field(..., min_length=20, max_length=2000)
    key_findings: list[ExecutiveKeyFindingAI] = Field(default_factory=list, max_length=8)
    business_implications: list[str] = Field(default_factory=list, max_length=6)
    recommended_actions: list[str] = Field(default_factory=list, max_length=6)
    limitations: list[str] = Field(default_factory=list, max_length=8)


# --- Section & Template Schemas ---


class ReportSectionConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(..., min_length=2, max_length=64)
    title: str = Field(..., min_length=2, max_length=160)
    enabled: bool = True
    order: int = Field(default=1, ge=1, le=50)
    include_charts: bool = True


class ReportTemplateCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template_name: str = Field(..., min_length=2, max_length=160)
    template_type: TemplateType = "custom"
    description: str = Field(default="", max_length=1000)
    sections: list[ReportSectionConfig] = Field(default_factory=list, max_length=20)
    design_configuration: dict[str, Any] = Field(default_factory=dict)


class ReportTemplateUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template_name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    sections: list[ReportSectionConfig] | None = Field(default=None, max_length=20)
    design_configuration: dict[str, Any] | None = None
    is_active: bool | None = None


class ReportTemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID | None = None
    template_name: str
    template_type: str
    description: str
    section_configuration_json: list[dict[str, Any]]
    design_configuration_json: dict[str, Any]
    version: int
    is_system_template: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


# --- Report Creation, Regeneration & Responses ---


class ReportPeriodInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preset: PeriodPreset = "previous_7_days"
    start: date | None = None
    end: date | None = None


class ReportCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_title: str | None = Field(default=None, min_length=2, max_length=240)
    report_type: ReportType = "weekly_market"
    template_id: uuid.UUID | None = None
    market_id: uuid.UUID | None = None
    competitor_ids: list[uuid.UUID] = Field(default_factory=list, max_length=25)
    categories: list[str] = Field(default_factory=list, max_length=15)
    period: ReportPeriodInput = Field(default_factory=ReportPeriodInput)
    timezone: str | None = Field(default=None, max_length=64)
    sections: list[ReportSectionConfig] = Field(default_factory=list, max_length=20)
    introduction_note: str | None = Field(default=None, max_length=1500)
    executive_notes: str | None = Field(default=None, max_length=1500)
    auto_generate: bool = True
    deliver_to_recipient_ids: list[uuid.UUID] = Field(default_factory=list, max_length=25)


class ReportRegenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(default="Manual report regeneration", min_length=3, max_length=500)
    template_id: uuid.UUID | None = None


class ReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    intelligence_run_id: uuid.UUID | None = None
    parent_report_id: uuid.UUID | None = None
    schedule_id: uuid.UUID | None = None
    report_title: str
    report_type: str
    template_id: uuid.UUID | None = None
    template_version: int
    market_id: uuid.UUID | None = None
    selected_competitor_ids_json: list[str]
    selected_categories_json: list[str]
    reporting_period_start: datetime
    reporting_period_end: datetime
    timezone: str
    report_status: str
    version_number: int
    regeneration_reason: str | None = None
    executive_summary: str
    total_pages: int
    file_size_bytes: int
    generated_at: datetime | None = None
    finalized_at: datetime | None = None
    archived_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ReportJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    report_id: uuid.UUID
    job_type: str
    status: str
    current_stage: str
    progress_percentage: int
    retry_count: int
    error_code: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


# --- Schedules ---


class ReportScheduleCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schedule_name: str = Field(..., min_length=2, max_length=160)
    report_type: ReportType = "weekly_market"
    template_id: uuid.UUID | None = None
    market_id: uuid.UUID | None = None
    schedule_frequency: ScheduleFrequency = "weekly"
    weekday: int = Field(default=0, ge=0, le=6)  # 0=Mon..6=Sun
    day_of_month: int = Field(default=1, ge=1, le=31)
    custom_interval_days: int = Field(default=7, ge=1, le=90)
    delivery_hour: int = Field(default=9, ge=0, le=23)
    delivery_minute: int = Field(default=0, ge=0, le=59)
    timezone: str = Field(default="UTC", max_length=64)
    competitor_ids: list[uuid.UUID] = Field(default_factory=list, max_length=25)
    categories: list[str] = Field(default_factory=list, max_length=15)
    recipient_ids: list[uuid.UUID] = Field(default_factory=list, max_length=25)
    delivery_method: DeliveryMethod = "link_and_pdf"
    auto_deliver: bool = True
    enabled: bool = True


class ReportScheduleUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schedule_name: str | None = Field(default=None, min_length=2, max_length=160)
    template_id: uuid.UUID | None = None
    schedule_frequency: ScheduleFrequency | None = None
    weekday: int | None = Field(default=None, ge=0, le=6)
    day_of_month: int | None = Field(default=None, ge=1, le=31)
    custom_interval_days: int | None = Field(default=None, ge=1, le=90)
    delivery_hour: int | None = Field(default=None, ge=0, le=23)
    delivery_minute: int | None = Field(default=None, ge=0, le=59)
    timezone: str | None = Field(default=None, max_length=64)
    recipient_ids: list[uuid.UUID] | None = Field(default=None, max_length=25)
    delivery_method: DeliveryMethod | None = None
    auto_deliver: bool | None = None
    enabled: bool | None = None


class ReportScheduleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    schedule_name: str
    report_type: str
    template_id: uuid.UUID | None = None
    market_id: uuid.UUID | None = None
    schedule_frequency: str
    schedule_configuration_json: dict[str, Any]
    timezone: str
    recipient_configuration_json: dict[str, Any]
    status: str
    enabled: bool
    next_run_at: datetime | None = None
    last_run_at: datetime | None = None
    last_status: str | None = None
    created_at: datetime
    updated_at: datetime


# --- Recipients & Deliveries ---


class ReportRecipientCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: str = Field(default="", max_length=160)
    is_primary: bool = False
    is_verified: bool = True
    delivery_method: DeliveryMethod = "link_and_pdf"


class ReportRecipientUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, max_length=160)
    is_primary: bool | None = None
    is_verified: bool | None = None
    is_active: bool | None = None
    delivery_method: DeliveryMethod | None = None


class ReportRecipientResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    email: str
    full_name: str
    is_primary: bool
    is_verified: bool
    is_active: bool
    unsubscribed_at: datetime | None = None
    delivery_preferences_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ReportDeliveryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    report_id: uuid.UUID
    schedule_id: uuid.UUID | None = None
    recipient_id: uuid.UUID | None = None
    recipient_email: str
    delivery_method: str
    provider: str
    provider_message_id: str | None = None
    delivery_status: str
    attempt_count: int
    last_attempt_at: datetime | None = None
    sent_at: datetime | None = None
    delivered_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
