"""SignalIntel Milestone 06 Automated Intelligence Reports & Delivery REST API (M06.77-M06.84)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.api.dependencies.permissions import require_header_permission
from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings, get_settings
from app.core.exceptions import ForbiddenException
from app.core.permissions import Permission
from app.db.session import get_db
from app.db.tenant_context import set_tenant_context
from app.schemas.reporting import (
    ReportCreateRequest,
    ReportRecipientCreateRequest,
    ReportRecipientUpdateRequest,
    ReportRegenerateRequest,
    ReportScheduleCreateRequest,
    ReportScheduleUpdateRequest,
    ReportTemplateCreateRequest,
    ReportTemplateUpdateRequest,
)
from app.services import reporting_service
from app.services.report_storage_service import verify_signed_download_token

router = APIRouter(prefix="/reports", tags=["Intelligence Reports"])
DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


# --- Analytics (M06.84) — declared before /{report_id} ---


@router.get("/analytics/overview", summary="Workspace reporting KPIs, next schedule, and usage")
async def get_reports_analytics_overview(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_READ))],
    settings: SettingsDep,
) -> dict[str, object]:
    data = reporting_service.get_analytics_overview(db, tenant=tenant, settings=settings)
    return {"success": True, "analytics": data}


@router.get("/analytics/delivery", summary="Email delivery analytics for workspace reports")
async def get_reports_analytics_delivery(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_READ))],
) -> dict[str, object]:
    data = reporting_service.get_analytics_delivery(db, tenant=tenant)
    return {"success": True, "analytics": data}


@router.get("/analytics/schedules", summary="Report schedule status summary")
async def get_reports_analytics_schedules(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_READ))],
) -> dict[str, object]:
    data = reporting_service.get_analytics_schedules(db, tenant=tenant)
    return {"success": True, "analytics": data}


# --- Templates (M06.80) ---


@router.get("/templates", summary="List system and workspace custom report templates")
async def list_report_templates(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_READ))],
) -> dict[str, object]:
    templates = reporting_service.list_templates(db, tenant=tenant)
    return {"success": True, "templates": [t.model_dump(mode="json") for t in templates]}


@router.post(
    "/templates",
    status_code=status.HTTP_201_CREATED,
    summary="Create a custom workspace report template",
)
async def create_report_template(
    payload: ReportTemplateCreateRequest,
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
    settings: SettingsDep,
) -> dict[str, object]:
    tpl = reporting_service.create_template(db, tenant=tenant, payload=payload, settings=settings)
    return {"success": True, "template": tpl.model_dump(mode="json")}


@router.get("/templates/{template_id}", summary="Get details for a report template")
async def get_report_template(
    template_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_READ))],
) -> dict[str, object]:
    tpl = reporting_service.get_template(db, tenant=tenant, template_id=template_id)
    return {"success": True, "template": tpl.model_dump(mode="json")}


@router.patch("/templates/{template_id}", summary="Update a custom template (increments version)")
async def update_report_template(
    template_id: Annotated[uuid.UUID, Path()],
    payload: ReportTemplateUpdateRequest,
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
    settings: SettingsDep,
) -> dict[str, object]:
    tpl = reporting_service.update_template(
        db, tenant=tenant, template_id=template_id, payload=payload, settings=settings
    )
    return {"success": True, "template": tpl.model_dump(mode="json")}


@router.delete("/templates/{template_id}", summary="Deactivate a custom report template")
async def delete_report_template(
    template_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
) -> dict[str, object]:
    res = reporting_service.delete_template(db, tenant=tenant, template_id=template_id)
    return {"success": True, "template": res}


# --- Schedules (M06.81) ---


@router.get("/schedules", summary="List workspace recurring report schedules")
async def list_report_schedules(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_READ))],
) -> dict[str, object]:
    schedules = reporting_service.list_schedules(db, tenant=tenant)
    return {"success": True, "schedules": [s.model_dump(mode="json") for s in schedules]}


@router.post(
    "/schedules",
    status_code=status.HTTP_201_CREATED,
    summary="Create a weekly, monthly, custom, or one-time report schedule",
)
async def create_report_schedule(
    payload: ReportScheduleCreateRequest,
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
    settings: SettingsDep,
) -> dict[str, object]:
    sched = reporting_service.create_schedule(db, tenant=tenant, payload=payload, settings=settings)
    return {"success": True, "schedule": sched.model_dump(mode="json")}


@router.get("/schedules/{schedule_id}", summary="Get a specific report schedule")
async def get_report_schedule(
    schedule_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_READ))],
) -> dict[str, object]:
    sched = reporting_service.get_schedule(db, tenant=tenant, schedule_id=schedule_id)
    return {"success": True, "schedule": sched.model_dump(mode="json")}


@router.patch("/schedules/{schedule_id}", summary="Update a report schedule")
async def update_report_schedule(
    schedule_id: Annotated[uuid.UUID, Path()],
    payload: ReportScheduleUpdateRequest,
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
) -> dict[str, object]:
    sched = reporting_service.update_schedule(
        db, tenant=tenant, schedule_id=schedule_id, payload=payload
    )
    return {"success": True, "schedule": sched.model_dump(mode="json")}


@router.delete("/schedules/{schedule_id}", summary="Delete a report schedule")
async def delete_report_schedule(
    schedule_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
) -> dict[str, object]:
    res = reporting_service.delete_schedule(db, tenant=tenant, schedule_id=schedule_id)
    return {"success": True, "schedule": res}


@router.post("/schedules/{schedule_id}/pause", summary="Pause an active report schedule")
async def pause_report_schedule(
    schedule_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
) -> dict[str, object]:
    sched = reporting_service.pause_schedule(db, tenant=tenant, schedule_id=schedule_id)
    return {"success": True, "schedule": sched.model_dump(mode="json")}


@router.post("/schedules/{schedule_id}/resume", summary="Resume a paused report schedule")
async def resume_report_schedule(
    schedule_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
) -> dict[str, object]:
    sched = reporting_service.resume_schedule(db, tenant=tenant, schedule_id=schedule_id)
    return {"success": True, "schedule": sched.model_dump(mode="json")}


# --- Recipients (M06.83) ---


@router.get("/recipients", summary="List workspace email report recipients")
async def list_report_recipients(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_READ))],
) -> dict[str, object]:
    recs = reporting_service.list_recipients(db, tenant=tenant)
    return {"success": True, "recipients": [r.model_dump(mode="json") for r in recs]}


@router.post(
    "/recipients",
    status_code=status.HTTP_201_CREATED,
    summary="Register an authorized report email recipient",
)
async def create_report_recipient(
    payload: ReportRecipientCreateRequest,
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
    settings: SettingsDep,
) -> dict[str, object]:
    rec = reporting_service.create_recipient(db, tenant=tenant, payload=payload, settings=settings)
    return {"success": True, "recipient": rec.model_dump(mode="json")}


@router.patch("/recipients/{recipient_id}", summary="Update recipient preferences or active state")
async def update_report_recipient(
    recipient_id: Annotated[uuid.UUID, Path()],
    payload: ReportRecipientUpdateRequest,
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
) -> dict[str, object]:
    rec = reporting_service.update_recipient(
        db, tenant=tenant, recipient_id=recipient_id, payload=payload
    )
    return {"success": True, "recipient": rec.model_dump(mode="json")}


@router.delete("/recipients/{recipient_id}", summary="Remove a report recipient")
async def delete_report_recipient(
    recipient_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
) -> dict[str, object]:
    res = reporting_service.delete_recipient(db, tenant=tenant, recipient_id=recipient_id)
    return {"success": True, "recipient": res}


# --- Deliveries (M06.82) ---


@router.get("/deliveries", summary="List report email delivery history")
async def list_report_deliveries(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_READ))],
    report_id: uuid.UUID | None = Query(default=None),
) -> dict[str, object]:
    deliveries = reporting_service.list_deliveries(db, tenant=tenant, report_id=report_id)
    return {"success": True, "deliveries": [d.model_dump(mode="json") for d in deliveries]}


@router.get("/deliveries/{delivery_id}", summary="Get details for a report delivery attempt")
async def get_report_delivery(
    delivery_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_READ))],
) -> dict[str, object]:
    deliv = reporting_service.get_delivery(db, tenant=tenant, delivery_id=delivery_id)
    return {"success": True, "delivery": deliv.model_dump(mode="json")}


@router.post("/deliveries/{delivery_id}/retry", summary="Retry an eligible failed report delivery")
async def retry_report_delivery(
    delivery_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
    settings: SettingsDep,
) -> dict[str, object]:
    deliv = reporting_service.retry_delivery(
        db, tenant=tenant, delivery_id=delivery_id, settings=settings
    )
    return {"success": True, "delivery": deliv.model_dump(mode="json")}


# --- Report Generation Jobs (M06.78) ---


@router.get("/jobs/{job_id}", summary="Get live progress for a report generation job")
async def get_report_job(
    job_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_READ))],
) -> dict[str, object]:
    job = reporting_service.get_job(db, tenant=tenant, job_id=job_id)
    return {"success": True, "job": job.model_dump(mode="json")}


@router.post("/jobs/{job_id}/cancel", summary="Cancel a queued or running report generation job")
async def cancel_report_job(
    job_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
) -> dict[str, object]:
    job = reporting_service.cancel_job(db, tenant=tenant, job_id=job_id)
    return {"success": True, "job": job.model_dump(mode="json")}


# --- Reports CRUD, Versioning, Preview & Downloads (M06.77 - M06.79) ---


@router.get("", summary="List workspace reports with filtering and pagination")
async def list_reports(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_READ))],
    settings: SettingsDep,
    report_type: str | None = Query(default=None),
    report_status: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    capped = min(page_size, settings.max_page_size)
    reports, total = reporting_service.list_reports(
        db,
        tenant=tenant,
        report_type=report_type,
        status_filter=report_status,
        search=search,
        page=page,
        page_size=capped,
    )
    return {
        "success": True,
        "reports": [r.model_dump(mode="json") for r in reports],
        "pagination": {"page": page, "page_size": capped, "total": total},
    }


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Create and asynchronously generate a new intelligence report",
)
async def create_report(
    payload: ReportCreateRequest,
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
    settings: SettingsDep,
) -> dict[str, object]:
    report, job = reporting_service.create_report(
        db,
        organization_id=tenant.organization_id,
        actor_user_id=tenant.user.id,
        payload=payload,
        settings=settings,
        enqueue=True,
    )
    return {
        "success": True,
        "report": report.model_dump(mode="json"),
        "job": job.model_dump(mode="json") if job else None,
    }


@router.get("/{report_id}", summary="Get metadata for a specific report")
async def get_report(
    report_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_READ))],
) -> dict[str, object]:
    report = reporting_service.get_report(db, tenant=tenant, report_id=report_id)
    return {"success": True, "report": report.model_dump(mode="json")}


@router.delete("/{report_id}", summary="Archive a report respecting retention rules")
async def archive_report(
    report_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
) -> dict[str, object]:
    res = reporting_service.archive_report(db, tenant=tenant, report_id=report_id)
    return {"success": True, "report": res}


@router.post(
    "/{report_id}/generate",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Queue asynchronous generation for a draft/failed report",
)
async def generate_report(
    report_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
    settings: SettingsDep,
) -> dict[str, object]:
    job = reporting_service.trigger_generate_for_existing_report(
        db, tenant=tenant, report_id=report_id, settings=settings, enqueue=True
    )
    return {"success": True, "job": job.model_dump(mode="json")}


@router.post(
    "/{report_id}/regenerate",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Regenerate a report as a new version while preserving the prior version",
)
async def regenerate_report(
    report_id: Annotated[uuid.UUID, Path()],
    payload: ReportRegenerateRequest,
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_MANAGE))],
    settings: SettingsDep,
) -> dict[str, object]:
    report, job = reporting_service.regenerate_report(
        db, tenant=tenant, report_id=report_id, payload=payload, settings=settings, enqueue=True
    )
    return {
        "success": True,
        "report": report.model_dump(mode="json"),
        "job": job.model_dump(mode="json"),
    }


@router.get("/{report_id}/versions", summary="List all preserved versions of a report")
async def list_report_versions(
    report_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_READ))],
) -> dict[str, object]:
    versions = reporting_service.list_report_versions(db, tenant=tenant, report_id=report_id)
    return {"success": True, "versions": [v.model_dump(mode="json") for v in versions]}


@router.get("/{report_id}/preview", summary="Render responsive HTML preview for a finalized report")
async def preview_report_html(
    report_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_READ))],
    settings: SettingsDep,
) -> HTMLResponse:
    html_str = reporting_service.get_report_preview_html(
        db, tenant=tenant, report_id=report_id, settings=settings
    )
    return HTMLResponse(content=html_str, status_code=200)


@router.get("/{report_id}/download", summary="Download PDF report (authenticated tenant session)")
async def download_report_pdf(
    report_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_header_permission(Permission.REPORTS_READ))],
    settings: SettingsDep,
) -> Response:
    pdf_bytes, filename = reporting_service.get_report_pdf_download(
        db,
        organization_id=tenant.organization_id,
        actor_user_id=tenant.user.id,
        report_id=report_id,
        settings=settings,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/{report_id}/signed-download",
    summary="Download PDF report via short-lived HMAC-signed token from email links",
)
async def download_report_pdf_signed(
    report_id: Annotated[uuid.UUID, Path()],
    token: str = Query(..., min_length=16),
    db: DbDep = None,
    settings: SettingsDep = None,
) -> Response:
    verified = verify_signed_download_token(
        settings=settings, token=token, expected_report_id=report_id
    )
    if verified is None:
        raise ForbiddenException("Signed download link is invalid or has expired.")
    org_id, _ = verified
    set_tenant_context(db, organization_id=org_id, user_id=None)
    pdf_bytes, filename = reporting_service.get_report_pdf_download(
        db,
        organization_id=org_id,
        actor_user_id=None,
        report_id=report_id,
        settings=settings,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
