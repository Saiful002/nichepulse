"""Centralized subscription entitlement readiness & usage tracking for Milestone 06 (M06.85-86).

No payment processing or billing is implemented here; plans are prepared declaratively
so Milestone 07+ subscription management can plug into a single policy layer.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.competitor_discovery import AIUsageLog
from app.models.reporting import Report, ReportDelivery, ReportRecipient, ReportSchedule


@dataclass(frozen=True)
class PlanEntitlement:
    plan_code: str
    display_name: str
    monthly_price_usd: int
    reports_per_month: int
    scheduled_reports_limit: int
    custom_templates_allowed: bool
    pdf_downloads_allowed: bool
    max_email_recipients: int
    historical_range_days: int


PLAN_ENTITLEMENTS: dict[str, PlanEntitlement] = {
    "basic": PlanEntitlement(
        plan_code="basic",
        display_name="Basic",
        monthly_price_usd=19,
        reports_per_month=8,
        scheduled_reports_limit=1,
        custom_templates_allowed=False,
        pdf_downloads_allowed=True,
        max_email_recipients=2,
        historical_range_days=30,
    ),
    "professional": PlanEntitlement(
        plan_code="professional",
        display_name="Professional",
        monthly_price_usd=49,
        reports_per_month=30,
        scheduled_reports_limit=5,
        custom_templates_allowed=True,
        pdf_downloads_allowed=True,
        max_email_recipients=10,
        historical_range_days=180,
    ),
    "custom_competitor_monitoring": PlanEntitlement(
        plan_code="custom_competitor_monitoring",
        display_name="Custom Competitor Monitoring",
        monthly_price_usd=99,
        reports_per_month=100,
        scheduled_reports_limit=15,
        custom_templates_allowed=True,
        pdf_downloads_allowed=True,
        max_email_recipients=25,
        historical_range_days=365,
    ),
    "enterprise": PlanEntitlement(
        plan_code="enterprise",
        display_name="Enterprise",
        monthly_price_usd=299,
        reports_per_month=500,
        scheduled_reports_limit=100,
        custom_templates_allowed=True,
        pdf_downloads_allowed=True,
        max_email_recipients=100,
        historical_range_days=730,
    ),
    "development_unlimited": PlanEntitlement(
        plan_code="development_unlimited",
        display_name="Development (Internal)",
        monthly_price_usd=0,
        reports_per_month=10000,
        scheduled_reports_limit=500,
        custom_templates_allowed=True,
        pdf_downloads_allowed=True,
        max_email_recipients=500,
        historical_range_days=3650,
    ),
}


def get_workspace_entitlement(settings: Settings, plan_code: str | None = None) -> PlanEntitlement:
    code = (plan_code or settings.default_workspace_plan or "development_unlimited").strip().lower()
    return PLAN_ENTITLEMENTS.get(code, PLAN_ENTITLEMENTS["development_unlimited"])


def get_workspace_reporting_usage(
    db: Session, *, organization_id: uuid.UUID, settings: Settings
) -> dict[str, Any]:
    """Compute real reporting usage metrics for entitlement visibility and future billing."""
    ent = get_workspace_entitlement(settings)
    month_start = datetime.now(UTC) - timedelta(days=30)

    reports_30d = int(
        db.execute(
            select(func.count(Report.id)).where(
                Report.organization_id == organization_id,
                Report.created_at >= month_start,
            )
        ).scalar_one()
        or 0
    )
    regenerated_30d = int(
        db.execute(
            select(func.count(Report.id)).where(
                Report.organization_id == organization_id,
                Report.parent_report_id.is_not(None),
                Report.created_at >= month_start,
            )
        ).scalar_one()
        or 0
    )
    active_schedules = int(
        db.execute(
            select(func.count(ReportSchedule.id)).where(
                ReportSchedule.organization_id == organization_id,
                ReportSchedule.enabled.is_(True),
                ReportSchedule.status == "active",
            )
        ).scalar_one()
        or 0
    )
    active_recipients = int(
        db.execute(
            select(func.count(ReportRecipient.id)).where(
                ReportRecipient.organization_id == organization_id,
                ReportRecipient.is_active.is_(True),
            )
        ).scalar_one()
        or 0
    )
    deliveries_30d = int(
        db.execute(
            select(func.count(ReportDelivery.id)).where(
                ReportDelivery.organization_id == organization_id,
                ReportDelivery.created_at >= month_start,
            )
        ).scalar_one()
        or 0
    )
    total_storage_bytes = int(
        db.execute(
            select(func.coalesce(func.sum(Report.file_size_bytes), 0)).where(
                Report.organization_id == organization_id,
            )
        ).scalar_one()
        or 0
    )
    ai_tokens_row = db.execute(
        select(
            func.coalesce(func.sum(AIUsageLog.input_tokens), 0),
            func.coalesce(func.sum(AIUsageLog.output_tokens), 0),
        ).where(
            AIUsageLog.organization_id == organization_id,
            AIUsageLog.ai_operation.like("report_%"),
            AIUsageLog.created_at >= month_start,
        )
    ).one()

    return {
        "plan": {
            "plan_code": ent.plan_code,
            "display_name": ent.display_name,
            "monthly_price_usd": ent.monthly_price_usd,
            "reports_per_month": ent.reports_per_month,
            "scheduled_reports_limit": ent.scheduled_reports_limit,
            "custom_templates_allowed": ent.custom_templates_allowed,
            "pdf_downloads_allowed": ent.pdf_downloads_allowed,
            "max_email_recipients": ent.max_email_recipients,
            "historical_range_days": ent.historical_range_days,
        },
        "usage_30d": {
            "reports_generated": reports_30d,
            "reports_regenerated": regenerated_30d,
            "active_schedules": active_schedules,
            "active_recipients": active_recipients,
            "email_deliveries": deliveries_30d,
            "pdf_storage_bytes": total_storage_bytes,
            "report_ai_input_tokens": int(ai_tokens_row[0] or 0),
            "report_ai_output_tokens": int(ai_tokens_row[1] or 0),
        },
    }
