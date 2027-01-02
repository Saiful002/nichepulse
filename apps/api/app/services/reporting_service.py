"""Milestone 06 Report Orchestrator, Templates, Scheduling, Email Delivery & Analytics Service."""

from __future__ import annotations

import calendar
import html
import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from redis import Redis
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.db.tenant_context import set_tenant_context
from app.models.organization import Organization
from app.models.reporting import (
    Report,
    ReportDelivery,
    ReportGenerationJob,
    ReportRecipient,
    ReportSchedule,
    ReportTemplate,
)
from app.schemas.reporting import (
    ReportCreateRequest,
    ReportDeliveryResponse,
    ReportJobResponse,
    ReportRecipientCreateRequest,
    ReportRecipientResponse,
    ReportRecipientUpdateRequest,
    ReportRegenerateRequest,
    ReportResponse,
    ReportScheduleCreateRequest,
    ReportScheduleResponse,
    ReportScheduleUpdateRequest,
    ReportTemplateCreateRequest,
    ReportTemplateResponse,
    ReportTemplateUpdateRequest,
)
from app.services.audit_service import record_audit_event
from app.services.email_service import EmailService, get_email_service
from app.services.gemini_service import GeminiService
from app.services.report_data_service import (
    assemble_report_snapshot,
    default_sections_for_report_type,
    ensure_system_templates,
    generate_executive_summary,
    resolve_reporting_period,
    validate_timezone,
)
from app.services.report_entitlement_service import (
    get_workspace_entitlement,
    get_workspace_reporting_usage,
)
from app.services.report_renderer_service import (
    render_report_html,
    render_report_pdf,
    validate_pdf_bytes,
)
from app.services.report_storage_service import (
    create_signed_download_token,
    get_report_storage,
    sanitize_filename,
)
from app.services.usage_service import commit_usage, reserve_usage

logger = logging.getLogger(__name__)

REPORT_QUEUE_KEY = "signalintel:reports:queue"
REPORT_PROCESSING_KEY = "signalintel:reports:processing"


def enqueue_report_job(settings: Settings, job_id: uuid.UUID, organization_id: uuid.UUID) -> bool:
    try:
        client = Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2)
        payload = json.dumps({"job_id": str(job_id), "organization_id": str(organization_id)})
        client.lpush(REPORT_QUEUE_KEY, payload)
        client.close()
        return True
    except Exception as exc:
        logger.warning("Failed to enqueue report job %s: %s", job_id, type(exc).__name__)
        return False


def _commit_with_rls(db: Session, org_id: uuid.UUID, user_id: uuid.UUID | None) -> None:
    db.commit()
    set_tenant_context(db, organization_id=org_id, user_id=user_id)


def compute_next_run_at(
    *,
    frequency: str,
    config: dict[str, Any],
    tz_name: str,
    after_utc: datetime | None = None,
) -> datetime | None:
    """Compute next UTC execution timestamp honoring IANA timezone, month-end, and DST (M06.41-45)."""
    tz = validate_timezone(tz_name)
    base_utc = after_utc or datetime.now(UTC)
    local_now = base_utc.astimezone(tz)
    hour = int(config.get("delivery_hour", 9))
    minute = int(config.get("delivery_minute", 0))

    if frequency == "one_time":
        target = local_now + timedelta(minutes=5)
        return target.astimezone(UTC)

    if frequency == "weekly":
        target_wd = int(config.get("weekday", 0)) % 7
        days_ahead = (target_wd - local_now.weekday()) % 7
        candidate = datetime(
            local_now.year, local_now.month, local_now.day, hour, minute, 0, tzinfo=tz
        ) + timedelta(days=days_ahead)
        if candidate <= local_now:
            candidate += timedelta(days=7)
        return candidate.astimezone(UTC)

    if frequency == "monthly":
        desired_day = max(1, min(31, int(config.get("day_of_month", 1))))
        year, month = local_now.year, local_now.month
        max_day = calendar.monthrange(year, month)[1]
        candidate = datetime(year, month, min(desired_day, max_day), hour, minute, 0, tzinfo=tz)
        if candidate <= local_now:
            month += 1
            if month > 12:
                month = 1
                year += 1
            max_day = calendar.monthrange(year, month)[1]
            candidate = datetime(year, month, min(desired_day, max_day), hour, minute, 0, tzinfo=tz)
        return candidate.astimezone(UTC)

    # Custom interval in days
    interval_days = max(1, min(90, int(config.get("custom_interval_days", 7))))
    candidate = datetime(
        local_now.year, local_now.month, local_now.day, hour, minute, 0, tzinfo=tz
    ) + timedelta(days=interval_days)
    return candidate.astimezone(UTC)


# --- Templates (M06.34 - M06.38, M06.80) ---


def list_templates(db: Session, *, tenant: TenantContext) -> list[ReportTemplateResponse]:
    ensure_system_templates(db)
    rows = (
        db.execute(
            select(ReportTemplate)
            .where(
                ReportTemplate.is_active.is_(True),
                (
                    (ReportTemplate.is_system_template.is_(True))
                    | (ReportTemplate.organization_id == tenant.organization_id)
                ),
            )
            .order_by(ReportTemplate.is_system_template.desc(), ReportTemplate.template_name.asc())
        )
        .scalars()
        .all()
    )
    return [ReportTemplateResponse.model_validate(r) for r in rows]


def get_template(
    db: Session, *, tenant: TenantContext, template_id: uuid.UUID
) -> ReportTemplateResponse:
    tpl = db.execute(
        select(ReportTemplate).where(
            ReportTemplate.id == template_id,
            (
                (ReportTemplate.is_system_template.is_(True))
                | (ReportTemplate.organization_id == tenant.organization_id)
            ),
        )
    ).scalar_one_or_none()
    if tpl is None:
        raise NotFoundException("Report template not found.")
    return ReportTemplateResponse.model_validate(tpl)


def create_template(
    db: Session,
    *,
    tenant: TenantContext,
    payload: ReportTemplateCreateRequest,
    settings: Settings,
) -> ReportTemplateResponse:
    ent = get_workspace_entitlement(settings)
    if not ent.custom_templates_allowed:
        raise BadRequestException("Custom templates are not available on the current plan.")
    if len(payload.sections) > settings.report_max_sections:
        raise BadRequestException(f"Maximum {settings.report_max_sections} sections allowed.")

    now = datetime.now(UTC)
    sections_list = (
        [s.model_dump() for s in payload.sections]
        if payload.sections
        else default_sections_for_report_type("custom")
    )
    tpl = ReportTemplate(
        organization_id=tenant.organization_id,
        template_name=payload.template_name.strip(),
        template_type=payload.template_type,
        description=payload.description.strip(),
        section_configuration_json=sections_list,
        design_configuration_json=payload.design_configuration or {"brand": "SignalIntel"},
        version=1,
        is_system_template=False,
        is_active=True,
        created_by_user_id=tenant.user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(tpl)
    db.flush()
    record_audit_event(
        db,
        action="report_template.created",
        resource_type="report_template",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=tpl.id,
        metadata={"template_name": tpl.template_name},
    )
    db.commit()
    return ReportTemplateResponse.model_validate(tpl)


def update_template(
    db: Session,
    *,
    tenant: TenantContext,
    template_id: uuid.UUID,
    payload: ReportTemplateUpdateRequest,
    settings: Settings,
) -> ReportTemplateResponse:
    tpl = db.execute(
        select(ReportTemplate).where(
            ReportTemplate.id == template_id,
            ReportTemplate.organization_id == tenant.organization_id,
            ReportTemplate.is_system_template.is_(False),
        )
    ).scalar_one_or_none()
    if tpl is None:
        raise NotFoundException("Custom report template not found.")
    if payload.template_name is not None:
        tpl.template_name = payload.template_name.strip()
    if payload.description is not None:
        tpl.description = payload.description.strip()
    if payload.sections is not None:
        if len(payload.sections) > settings.report_max_sections:
            raise BadRequestException(f"Maximum {settings.report_max_sections} sections allowed.")
        tpl.section_configuration_json = [s.model_dump() for s in payload.sections]
    if payload.design_configuration is not None:
        tpl.design_configuration_json = payload.design_configuration
    if payload.is_active is not None:
        tpl.is_active = payload.is_active
    tpl.version += 1
    tpl.updated_at = datetime.now(UTC)
    db.commit()
    return ReportTemplateResponse.model_validate(tpl)


def delete_template(
    db: Session, *, tenant: TenantContext, template_id: uuid.UUID
) -> dict[str, Any]:
    tpl = db.execute(
        select(ReportTemplate).where(
            ReportTemplate.id == template_id,
            ReportTemplate.organization_id == tenant.organization_id,
            ReportTemplate.is_system_template.is_(False),
        )
    ).scalar_one_or_none()
    if tpl is None:
        raise NotFoundException("Custom report template not found.")
    tpl.is_active = False
    tpl.updated_at = datetime.now(UTC)
    db.commit()
    return {"id": str(tpl.id), "is_active": False}


# --- Reports & Async Generation (M06.04 - M06.18, M06.77 - M06.79) ---


def create_report(
    db: Session,
    *,
    organization_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    payload: ReportCreateRequest,
    settings: Settings,
    schedule_id: uuid.UUID | None = None,
    schedule_execution_key: str | None = None,
    job_type: str = "manual",
    enqueue: bool = True,
) -> tuple[ReportResponse, ReportJobResponse | None]:
    if not settings.report_engine_enabled:
        raise BadRequestException("Report engine is currently disabled.")

    active_jobs = int(
        db.execute(
            select(func.count(ReportGenerationJob.id)).where(
                ReportGenerationJob.organization_id == organization_id,
                ReportGenerationJob.status.in_(("queued", "running")),
            )
        ).scalar_one()
        or 0
    )
    if active_jobs >= settings.report_max_concurrent_jobs:
        raise ConflictException(
            f"Maximum concurrent report generation jobs ({settings.report_max_concurrent_jobs}) reached."
        )

    # Idempotency guard for scheduled runs (M06.46)
    if schedule_execution_key:
        existing_sched = db.execute(
            select(Report).where(
                Report.organization_id == organization_id,
                Report.schedule_execution_key == schedule_execution_key,
            )
        ).scalar_one_or_none()
        if existing_sched is not None:
            return ReportResponse.model_validate(existing_sched), None

    org = db.execute(
        select(Organization).where(Organization.id == organization_id)
    ).scalar_one_or_none()
    tz_name = payload.timezone or (org.timezone if org else "UTC") or "UTC"
    validate_timezone(tz_name)

    p_start, p_end = resolve_reporting_period(
        preset=payload.period.preset,
        start_date=payload.period.start,
        end_date=payload.period.end,
        tz_name=tz_name,
    )

    tpl_version = 1
    sections_cfg: list[dict[str, Any]] = []
    if payload.template_id:
        tpl = db.execute(
            select(ReportTemplate).where(
                ReportTemplate.id == payload.template_id,
                (
                    (ReportTemplate.is_system_template.is_(True))
                    | (ReportTemplate.organization_id == organization_id)
                ),
            )
        ).scalar_one_or_none()
        if tpl is None:
            raise BadRequestException("Selected report template is not accessible.")
        tpl_version = tpl.version
        sections_cfg = list(tpl.section_configuration_json or [])

    if payload.sections:
        sections_cfg = [s.model_dump() for s in payload.sections]
    elif not sections_cfg:
        sections_cfg = default_sections_for_report_type(payload.report_type)

    default_title = (
        f"SignalIntel {payload.report_type.replace('_', ' ').title()} Report "
        f"({p_start.strftime('%Y-%m-%d')} to {p_end.strftime('%Y-%m-%d')})"
    )
    now = datetime.now(UTC)
    report = Report(
        organization_id=organization_id,
        schedule_id=schedule_id,
        schedule_execution_key=schedule_execution_key,
        report_title=(payload.report_title or default_title).strip(),
        report_type=payload.report_type,
        template_id=payload.template_id,
        template_version=tpl_version,
        market_id=payload.market_id,
        selected_competitor_ids_json=[str(c) for c in payload.competitor_ids],
        selected_categories_json=list(payload.categories),
        section_overrides_json=sections_cfg,
        reporting_period_start=p_start,
        reporting_period_end=p_end,
        timezone=tz_name,
        report_status="queued",
        version_number=1,
        report_data_snapshot_json={
            "introduction_note": payload.introduction_note or "",
            "executive_notes": payload.executive_notes or "",
            "deliver_to_recipient_ids": [str(r) for r in payload.deliver_to_recipient_ids],
        },
        generated_by_user_id=actor_user_id,
        created_at=now,
        updated_at=now,
    )
    db.add(report)
    db.flush()

    if job_type != "scheduled":
        usage_res = reserve_usage(
            db,
            organization_id=organization_id,
            metric="reports_generated",
            quantity=1,
            idempotency_key=f"report:{report.id}",
            settings=settings,
            job_id=str(report.id),
        )
        commit_usage(
            db,
            organization_id=organization_id,
            reservation_id=usage_res.id,
            resource_type="report",
            resource_id=str(report.id),
        )

    job: ReportGenerationJob | None = None
    if payload.auto_generate:
        job = ReportGenerationJob(
            organization_id=organization_id,
            report_id=report.id,
            requested_by_user_id=actor_user_id,
            job_type=job_type,
            status="queued",
            current_stage="queued",
            progress_percentage=5,
            created_at=now,
            updated_at=now,
        )
        db.add(job)
        db.flush()

    record_audit_event(
        db,
        action="report.created",
        resource_type="report",
        actor_user_id=actor_user_id,
        organization_id=organization_id,
        resource_id=report.id,
        metadata={"report_type": report.report_type, "version": report.version_number},
    )
    db.commit()

    if job is not None and enqueue:
        enqueue_report_job(settings, job.id, organization_id)

    return (
        ReportResponse.model_validate(report),
        ReportJobResponse.model_validate(job) if job else None,
    )


def regenerate_report(
    db: Session,
    *,
    tenant: TenantContext,
    report_id: uuid.UUID,
    payload: ReportRegenerateRequest,
    settings: Settings,
    enqueue: bool = True,
) -> tuple[ReportResponse, ReportJobResponse]:
    """Create a new report version without overwriting the previous finalized report (M06.58)."""
    orig = db.execute(
        select(Report).where(
            Report.id == report_id,
            Report.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if orig is None:
        raise NotFoundException("Report not found.")

    root_id = orig.parent_report_id or orig.id
    max_ver = int(
        db.execute(
            select(func.coalesce(func.max(Report.version_number), 1)).where(
                Report.organization_id == tenant.organization_id,
                ((Report.id == root_id) | (Report.parent_report_id == root_id)),
            )
        ).scalar_one()
        or 1
    )

    now = datetime.now(UTC)
    new_report = Report(
        organization_id=tenant.organization_id,
        parent_report_id=root_id,
        report_title=orig.report_title,
        report_type=orig.report_type,
        template_id=payload.template_id or orig.template_id,
        template_version=orig.template_version,
        market_id=orig.market_id,
        selected_competitor_ids_json=list(orig.selected_competitor_ids_json or []),
        selected_categories_json=list(orig.selected_categories_json or []),
        section_overrides_json=list(orig.section_overrides_json or []),
        reporting_period_start=orig.reporting_period_start,
        reporting_period_end=orig.reporting_period_end,
        timezone=orig.timezone,
        report_status="queued",
        version_number=max_ver + 1,
        regeneration_reason=payload.reason.strip(),
        report_data_snapshot_json={},
        generated_by_user_id=tenant.user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(new_report)
    db.flush()

    job = ReportGenerationJob(
        organization_id=tenant.organization_id,
        report_id=new_report.id,
        requested_by_user_id=tenant.user.id,
        job_type="regeneration",
        status="queued",
        current_stage="queued",
        progress_percentage=5,
        created_at=now,
        updated_at=now,
    )
    db.add(job)
    db.flush()

    record_audit_event(
        db,
        action="report.regenerated",
        resource_type="report",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=new_report.id,
        metadata={"parent_report_id": str(root_id), "version": new_report.version_number},
    )
    db.commit()

    if enqueue:
        enqueue_report_job(settings, job.id, tenant.organization_id)

    return ReportResponse.model_validate(new_report), ReportJobResponse.model_validate(job)


def trigger_generate_for_existing_report(
    db: Session,
    *,
    tenant: TenantContext,
    report_id: uuid.UUID,
    settings: Settings,
    enqueue: bool = True,
) -> ReportJobResponse:
    report = db.execute(
        select(Report).where(
            Report.id == report_id,
            Report.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if report is None:
        raise NotFoundException("Report not found.")
    if report.finalized_at is not None and report.report_status == "ready":
        raise BadRequestException(
            "Report is already finalized. Use /regenerate to create a new version."
        )

    now = datetime.now(UTC)
    job = ReportGenerationJob(
        organization_id=tenant.organization_id,
        report_id=report.id,
        requested_by_user_id=tenant.user.id,
        job_type="manual",
        status="queued",
        current_stage="queued",
        progress_percentage=5,
        created_at=now,
        updated_at=now,
    )
    db.add(job)
    db.commit()
    if enqueue:
        enqueue_report_job(settings, job.id, tenant.organization_id)
    return ReportJobResponse.model_validate(job)


def execute_report_generation_job(
    db: Session,
    *,
    job_id: uuid.UUID,
    settings: Settings,
    gemini: GeminiService | None = None,
    email_service: EmailService | None = None,
) -> ReportGenerationJob:
    """Execute full asynchronous report pipeline with RLS safety and immutable snapshotting."""
    job = db.execute(
        select(ReportGenerationJob).where(ReportGenerationJob.id == job_id)
    ).scalar_one_or_none()
    if job is None:
        raise NotFoundException("Report generation job not found.")
    if job.status in ("completed", "cancelled"):
        return job

    org_id = job.organization_id
    actor_id = job.requested_by_user_id
    report = db.execute(
        select(Report).where(Report.id == job.report_id, Report.organization_id == org_id)
    ).scalar_one_or_none()
    if report is None:
        raise NotFoundException("Associated report not found.")

    now = datetime.now(UTC)
    job.status = "running"
    job.started_at = job.started_at or now
    job.current_stage = "assembling_data"
    job.progress_percentage = 20
    report.report_status = "generating"
    _commit_with_rls(db, org_id, actor_id)

    try:
        prev_meta = report.report_data_snapshot_json or {}
        intro_note = prev_meta.get("introduction_note", "")
        exec_notes = prev_meta.get("executive_notes", "")
        deliver_ids = [uuid.UUID(x) for x in prev_meta.get("deliver_to_recipient_ids", [])]

        # Stage 1: Assemble snapshot from M05 intelligence
        snapshot = assemble_report_snapshot(
            db,
            organization_id=org_id,
            report_title=report.report_title,
            report_type=report.report_type,
            period_start=report.reporting_period_start,
            period_end=report.reporting_period_end,
            timezone_name=report.timezone,
            market_id=report.market_id,
            competitor_ids=[uuid.UUID(c) for c in (report.selected_competitor_ids_json or [])],
            categories=list(report.selected_categories_json or []),
            sections_config=list(
                report.section_overrides_json
                or default_sections_for_report_type(report.report_type)
            ),
            introduction_note=intro_note,
            executive_notes=exec_notes,
            settings=settings,
        )

        # Stage 2: Gemini Executive Summary
        job.current_stage = "generating_summary"
        job.progress_percentage = 45
        _commit_with_rls(db, org_id, actor_id)

        active_gemini = gemini
        if active_gemini is None and settings.gemini_api_key and settings.app_env != "test":
            active_gemini = GeminiService(settings)
        exec_summary = generate_executive_summary(
            db,
            organization_id=org_id,
            snapshot=snapshot,
            settings=settings,
            gemini=active_gemini,
        )
        snapshot["executive_summary"] = exec_summary

        # Stage 3: Render HTML Preview
        job.current_stage = "rendering_html"
        job.progress_percentage = 65
        _commit_with_rls(db, org_id, actor_id)
        html_content = render_report_html(snapshot)

        # Stage 4: Render & Validate PDF
        job.current_stage = "generating_pdf"
        job.progress_percentage = 80
        _commit_with_rls(db, org_id, actor_id)
        pdf_bytes, total_pages = render_report_pdf(snapshot, settings)

        job.current_stage = "validating_pdf"
        report.report_status = "validating"
        job.progress_percentage = 90
        _commit_with_rls(db, org_id, actor_id)
        is_valid, val_err = validate_pdf_bytes(pdf_bytes, page_count=total_pages, settings=settings)
        if not is_valid:
            raise ValueError(val_err or "PDF validation failed.")

        # Stage 5: Store Artifacts Securely
        storage = get_report_storage(settings)
        html_key = storage.save_bytes(
            organization_id=org_id,
            report_id=report.id,
            version=report.version_number,
            ext="html",
            data=html_content.encode("utf-8"),
        )
        pdf_key = storage.save_bytes(
            organization_id=org_id,
            report_id=report.id,
            version=report.version_number,
            ext="pdf",
            data=pdf_bytes,
        )

        done_at = datetime.now(UTC)
        report.report_data_snapshot_json = snapshot
        report.html_storage_key = html_key
        report.pdf_storage_key = pdf_key
        report.executive_summary = exec_summary.get("overview", "")
        report.total_pages = total_pages
        report.file_size_bytes = len(pdf_bytes)
        report.report_status = "ready"
        report.generated_at = done_at
        report.finalized_at = done_at
        report.updated_at = done_at

        job.status = "completed"
        job.current_stage = "completed"
        job.progress_percentage = 100
        job.completed_at = done_at
        job.updated_at = done_at

        record_audit_event(
            db,
            action="report.finalized",
            resource_type="report",
            actor_user_id=actor_id,
            organization_id=org_id,
            resource_id=report.id,
            metadata={"total_pages": total_pages, "file_size_bytes": len(pdf_bytes)},
        )
        _commit_with_rls(db, org_id, actor_id)

        # Stage 6: Optional Email Delivery if recipients were requested or scheduled
        if deliver_ids and (settings.report_email_enabled or email_service is not None):
            dispatch_report_to_recipients(
                db,
                organization_id=org_id,
                report=report,
                recipient_ids=deliver_ids,
                schedule_id=report.schedule_id,
                settings=settings,
                email_service=email_service,
            )

        return job
    except Exception as exc:
        logger.exception("Report generation job %s failed: %s", job_id, type(exc).__name__)
        db.rollback()
        set_tenant_context(db, organization_id=org_id, user_id=actor_id)
        f_job = db.execute(
            select(ReportGenerationJob).where(ReportGenerationJob.id == job_id)
        ).scalar_one_or_none()
        f_rep = db.execute(
            select(Report).where(Report.id == job.report_id, Report.organization_id == org_id)
        ).scalar_one_or_none()
        fail_at = datetime.now(UTC)
        if f_job:
            f_job.status = "failed"
            f_job.error_code = "report_generation_error"
            f_job.error_message = str(exc)[:450]
            f_job.completed_at = fail_at
            f_job.updated_at = fail_at
        if f_rep:
            f_rep.report_status = "failed"
            f_rep.updated_at = fail_at
        db.commit()
        return f_job or job


def list_reports(
    db: Session,
    *,
    tenant: TenantContext,
    report_type: str | None = None,
    status_filter: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[ReportResponse], int]:
    stmt = select(Report).where(Report.organization_id == tenant.organization_id)
    if report_type:
        stmt = stmt.where(Report.report_type == report_type)
    if status_filter:
        stmt = stmt.where(Report.report_status == status_filter)
    if search:
        stmt = stmt.where(Report.report_title.ilike(f"%{search.strip()}%"))
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one() or 0)
    rows = (
        db.execute(
            stmt.order_by(Report.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
        .scalars()
        .all()
    )
    return [ReportResponse.model_validate(r) for r in rows], total


def get_report(db: Session, *, tenant: TenantContext, report_id: uuid.UUID) -> ReportResponse:
    rep = db.execute(
        select(Report).where(
            Report.id == report_id, Report.organization_id == tenant.organization_id
        )
    ).scalar_one_or_none()
    if rep is None:
        raise NotFoundException("Report not found.")
    return ReportResponse.model_validate(rep)


def list_report_versions(
    db: Session, *, tenant: TenantContext, report_id: uuid.UUID
) -> list[ReportResponse]:
    rep = db.execute(
        select(Report).where(
            Report.id == report_id, Report.organization_id == tenant.organization_id
        )
    ).scalar_one_or_none()
    if rep is None:
        raise NotFoundException("Report not found.")
    root_id = rep.parent_report_id or rep.id
    rows = (
        db.execute(
            select(Report)
            .where(
                Report.organization_id == tenant.organization_id,
                ((Report.id == root_id) | (Report.parent_report_id == root_id)),
            )
            .order_by(Report.version_number.desc())
        )
        .scalars()
        .all()
    )
    return [ReportResponse.model_validate(r) for r in rows]


def archive_report(db: Session, *, tenant: TenantContext, report_id: uuid.UUID) -> dict[str, Any]:
    rep = db.execute(
        select(Report).where(
            Report.id == report_id, Report.organization_id == tenant.organization_id
        )
    ).scalar_one_or_none()
    if rep is None:
        raise NotFoundException("Report not found.")
    now = datetime.now(UTC)
    rep.report_status = "archived"
    rep.archived_at = now
    rep.updated_at = now
    record_audit_event(
        db,
        action="report.archived",
        resource_type="report",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=rep.id,
    )
    db.commit()
    return {"id": str(rep.id), "report_status": "archived"}


def get_report_preview_html(
    db: Session, *, tenant: TenantContext, report_id: uuid.UUID, settings: Settings
) -> str:
    rep = db.execute(
        select(Report).where(
            Report.id == report_id, Report.organization_id == tenant.organization_id
        )
    ).scalar_one_or_none()
    if rep is None:
        raise NotFoundException("Report not found.")
    if rep.report_status not in ("ready", "archived") or not rep.html_storage_key:
        raise BadRequestException("Report HTML preview is not ready yet.")
    storage = get_report_storage(settings)
    return storage.read_bytes(rep.html_storage_key).decode("utf-8")


def get_report_pdf_download(
    db: Session,
    *,
    organization_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    report_id: uuid.UUID,
    settings: Settings,
) -> tuple[bytes, str]:
    rep = db.execute(
        select(Report).where(Report.id == report_id, Report.organization_id == organization_id)
    ).scalar_one_or_none()
    if rep is None:
        raise NotFoundException("Report not found.")
    if rep.report_status not in ("ready", "archived") or not rep.pdf_storage_key:
        raise BadRequestException("Report PDF is not ready yet.")
    storage = get_report_storage(settings)
    data = storage.read_bytes(rep.pdf_storage_key)
    filename = f"{sanitize_filename(rep.report_title)}-v{rep.version_number}.pdf"
    record_audit_event(
        db,
        action="report.downloaded",
        resource_type="report",
        actor_user_id=actor_user_id,
        organization_id=organization_id,
        resource_id=rep.id,
        metadata={"filename": filename, "version": rep.version_number},
    )
    db.commit()
    return data, filename


def get_job(db: Session, *, tenant: TenantContext, job_id: uuid.UUID) -> ReportJobResponse:
    job = db.execute(
        select(ReportGenerationJob).where(
            ReportGenerationJob.id == job_id,
            ReportGenerationJob.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if job is None:
        raise NotFoundException("Report generation job not found.")
    return ReportJobResponse.model_validate(job)


def cancel_job(db: Session, *, tenant: TenantContext, job_id: uuid.UUID) -> ReportJobResponse:
    job = db.execute(
        select(ReportGenerationJob).where(
            ReportGenerationJob.id == job_id,
            ReportGenerationJob.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if job is None:
        raise NotFoundException("Report generation job not found.")
    if job.status not in ("queued", "running"):
        raise BadRequestException(f"Cannot cancel report job in '{job.status}' status.")
    job.status = "cancelled"
    job.completed_at = datetime.now(UTC)
    job.updated_at = job.completed_at
    db.commit()
    return ReportJobResponse.model_validate(job)


# --- Schedules (M06.39 - M06.47, M06.81) ---


def list_schedules(db: Session, *, tenant: TenantContext) -> list[ReportScheduleResponse]:
    rows = (
        db.execute(
            select(ReportSchedule)
            .where(ReportSchedule.organization_id == tenant.organization_id)
            .order_by(ReportSchedule.created_at.desc())
        )
        .scalars()
        .all()
    )
    return [ReportScheduleResponse.model_validate(r) for r in rows]


def create_schedule(
    db: Session,
    *,
    tenant: TenantContext,
    payload: ReportScheduleCreateRequest,
    settings: Settings,
) -> ReportScheduleResponse:
    validate_timezone(payload.timezone)
    ent = get_workspace_entitlement(settings)
    active_count = int(
        db.execute(
            select(func.count(ReportSchedule.id)).where(
                ReportSchedule.organization_id == tenant.organization_id,
                ReportSchedule.enabled.is_(True),
            )
        ).scalar_one()
        or 0
    )
    if active_count >= ent.scheduled_reports_limit:
        raise BadRequestException(
            f"Plan limit reached: maximum {ent.scheduled_reports_limit} active schedules."
        )

    cfg = {
        "weekday": payload.weekday,
        "day_of_month": payload.day_of_month,
        "custom_interval_days": payload.custom_interval_days,
        "delivery_hour": payload.delivery_hour,
        "delivery_minute": payload.delivery_minute,
        "competitor_ids": [str(c) for c in payload.competitor_ids],
        "categories": list(payload.categories),
    }
    rec_cfg = {
        "recipient_ids": [str(r) for r in payload.recipient_ids],
        "delivery_method": payload.delivery_method,
        "auto_deliver": payload.auto_deliver,
    }
    now = datetime.now(UTC)
    next_run = (
        compute_next_run_at(
            frequency=payload.schedule_frequency,
            config=cfg,
            tz_name=payload.timezone,
            after_utc=now,
        )
        if payload.enabled
        else None
    )
    sched = ReportSchedule(
        organization_id=tenant.organization_id,
        created_by_user_id=tenant.user.id,
        schedule_name=payload.schedule_name.strip(),
        report_type=payload.report_type,
        template_id=payload.template_id,
        market_id=payload.market_id,
        schedule_frequency=payload.schedule_frequency,
        schedule_configuration_json=cfg,
        timezone=payload.timezone,
        recipient_configuration_json=rec_cfg,
        status="active" if payload.enabled else "disabled",
        enabled=payload.enabled,
        next_run_at=next_run,
        created_at=now,
        updated_at=now,
    )
    db.add(sched)
    db.flush()
    record_audit_event(
        db,
        action="report_schedule.created",
        resource_type="report_schedule",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=sched.id,
        metadata={"frequency": sched.schedule_frequency, "timezone": sched.timezone},
    )
    db.commit()
    return ReportScheduleResponse.model_validate(sched)


def get_schedule(
    db: Session, *, tenant: TenantContext, schedule_id: uuid.UUID
) -> ReportScheduleResponse:
    sched = db.execute(
        select(ReportSchedule).where(
            ReportSchedule.id == schedule_id,
            ReportSchedule.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if sched is None:
        raise NotFoundException("Report schedule not found.")
    return ReportScheduleResponse.model_validate(sched)


def update_schedule(
    db: Session,
    *,
    tenant: TenantContext,
    schedule_id: uuid.UUID,
    payload: ReportScheduleUpdateRequest,
) -> ReportScheduleResponse:
    sched = db.execute(
        select(ReportSchedule).where(
            ReportSchedule.id == schedule_id,
            ReportSchedule.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if sched is None:
        raise NotFoundException("Report schedule not found.")

    cfg = dict(sched.schedule_configuration_json or {})
    rec_cfg = dict(sched.recipient_configuration_json or {})

    if payload.schedule_name is not None:
        sched.schedule_name = payload.schedule_name.strip()
    if payload.template_id is not None:
        sched.template_id = payload.template_id
    if payload.schedule_frequency is not None:
        sched.schedule_frequency = payload.schedule_frequency
    if payload.timezone is not None:
        validate_timezone(payload.timezone)
        sched.timezone = payload.timezone
    for k in (
        "weekday",
        "day_of_month",
        "custom_interval_days",
        "delivery_hour",
        "delivery_minute",
    ):
        val = getattr(payload, k)
        if val is not None:
            cfg[k] = val
    if payload.recipient_ids is not None:
        rec_cfg["recipient_ids"] = [str(r) for r in payload.recipient_ids]
    if payload.delivery_method is not None:
        rec_cfg["delivery_method"] = payload.delivery_method
    if payload.auto_deliver is not None:
        rec_cfg["auto_deliver"] = payload.auto_deliver
    if payload.enabled is not None:
        sched.enabled = payload.enabled
        sched.status = "active" if payload.enabled else "disabled"

    sched.schedule_configuration_json = cfg
    sched.recipient_configuration_json = rec_cfg
    if sched.enabled and sched.status == "active":
        sched.next_run_at = compute_next_run_at(
            frequency=sched.schedule_frequency, config=cfg, tz_name=sched.timezone
        )
    sched.updated_at = datetime.now(UTC)
    db.commit()
    return ReportScheduleResponse.model_validate(sched)


def pause_schedule(
    db: Session, *, tenant: TenantContext, schedule_id: uuid.UUID
) -> ReportScheduleResponse:
    sched = db.execute(
        select(ReportSchedule).where(
            ReportSchedule.id == schedule_id,
            ReportSchedule.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if sched is None:
        raise NotFoundException("Report schedule not found.")
    sched.status = "paused"
    sched.enabled = False
    sched.updated_at = datetime.now(UTC)
    record_audit_event(
        db,
        action="report_schedule.paused",
        resource_type="report_schedule",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=sched.id,
    )
    db.commit()
    return ReportScheduleResponse.model_validate(sched)


def resume_schedule(
    db: Session, *, tenant: TenantContext, schedule_id: uuid.UUID
) -> ReportScheduleResponse:
    sched = db.execute(
        select(ReportSchedule).where(
            ReportSchedule.id == schedule_id,
            ReportSchedule.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if sched is None:
        raise NotFoundException("Report schedule not found.")
    sched.status = "active"
    sched.enabled = True
    sched.next_run_at = compute_next_run_at(
        frequency=sched.schedule_frequency,
        config=sched.schedule_configuration_json or {},
        tz_name=sched.timezone,
    )
    sched.updated_at = datetime.now(UTC)
    db.commit()
    return ReportScheduleResponse.model_validate(sched)


def delete_schedule(
    db: Session, *, tenant: TenantContext, schedule_id: uuid.UUID
) -> dict[str, Any]:
    sched = db.execute(
        select(ReportSchedule).where(
            ReportSchedule.id == schedule_id,
            ReportSchedule.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if sched is None:
        raise NotFoundException("Report schedule not found.")
    db.delete(sched)
    db.commit()
    return {"id": str(schedule_id), "deleted": True}


# --- Recipients & Email Delivery (M06.48 - M06.54, M06.82 - M06.83) ---


def list_recipients(db: Session, *, tenant: TenantContext) -> list[ReportRecipientResponse]:
    rows = (
        db.execute(
            select(ReportRecipient)
            .where(ReportRecipient.organization_id == tenant.organization_id)
            .order_by(ReportRecipient.is_primary.desc(), ReportRecipient.created_at.asc())
        )
        .scalars()
        .all()
    )
    return [ReportRecipientResponse.model_validate(r) for r in rows]


def create_recipient(
    db: Session,
    *,
    tenant: TenantContext,
    payload: ReportRecipientCreateRequest,
    settings: Settings,
) -> ReportRecipientResponse:
    ent = get_workspace_entitlement(settings)
    current = int(
        db.execute(
            select(func.count(ReportRecipient.id)).where(
                ReportRecipient.organization_id == tenant.organization_id
            )
        ).scalar_one()
        or 0
    )
    if current >= ent.max_email_recipients:
        raise BadRequestException(f"Plan limit reached: max {ent.max_email_recipients} recipients.")

    norm = payload.email.strip().lower()
    existing = db.execute(
        select(ReportRecipient).where(
            ReportRecipient.organization_id == tenant.organization_id,
            ReportRecipient.normalized_email == norm,
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise ConflictException("This email address is already registered as a report recipient.")

    now = datetime.now(UTC)
    rec = ReportRecipient(
        organization_id=tenant.organization_id,
        email=payload.email.strip(),
        normalized_email=norm,
        full_name=payload.full_name.strip(),
        is_primary=payload.is_primary,
        is_verified=payload.is_verified,
        is_active=True,
        delivery_preferences_json={"delivery_method": payload.delivery_method},
        created_by_user_id=tenant.user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(rec)
    db.commit()
    return ReportRecipientResponse.model_validate(rec)


def update_recipient(
    db: Session,
    *,
    tenant: TenantContext,
    recipient_id: uuid.UUID,
    payload: ReportRecipientUpdateRequest,
) -> ReportRecipientResponse:
    rec = db.execute(
        select(ReportRecipient).where(
            ReportRecipient.id == recipient_id,
            ReportRecipient.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if rec is None:
        raise NotFoundException("Report recipient not found.")
    if payload.full_name is not None:
        rec.full_name = payload.full_name.strip()
    if payload.is_primary is not None:
        rec.is_primary = payload.is_primary
    if payload.is_verified is not None:
        rec.is_verified = payload.is_verified
    if payload.is_active is not None:
        rec.is_active = payload.is_active
        if not payload.is_active:
            rec.unsubscribed_at = datetime.now(UTC)
        else:
            rec.unsubscribed_at = None
    if payload.delivery_method is not None:
        prefs = dict(rec.delivery_preferences_json or {})
        prefs["delivery_method"] = payload.delivery_method
        rec.delivery_preferences_json = prefs
    rec.updated_at = datetime.now(UTC)
    db.commit()
    return ReportRecipientResponse.model_validate(rec)


def delete_recipient(
    db: Session, *, tenant: TenantContext, recipient_id: uuid.UUID
) -> dict[str, Any]:
    rec = db.execute(
        select(ReportRecipient).where(
            ReportRecipient.id == recipient_id,
            ReportRecipient.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if rec is None:
        raise NotFoundException("Report recipient not found.")
    db.delete(rec)
    db.commit()
    return {"id": str(recipient_id), "deleted": True}


def _send_single_delivery(
    db: Session,
    *,
    delivery: ReportDelivery,
    report: Report,
    settings: Settings,
    email_service: EmailService,
) -> ReportDelivery:
    token, expires_at = create_signed_download_token(
        settings=settings,
        organization_id=report.organization_id,
        report_id=report.id,
    )
    download_url = f"{settings.backend_url.rstrip('/')}/api/v1/reports/{report.id}/signed-download?token={token}"
    subject = f"Your {report.report_type.replace('_', ' ').title()} Report — SignalIntel"
    summary_text = (
        report.executive_summary or "Your SignalIntel market intelligence report is ready."
    )
    text_body = (
        f"Hello,\n\n"
        f"Your SignalIntel report '{report.report_title}' is ready.\n"
        f"Reporting Period: {report.reporting_period_start.strftime('%Y-%m-%d')} to "
        f"{report.reporting_period_end.strftime('%Y-%m-%d')} ({report.timezone})\n\n"
        f"Executive Summary:\n{summary_text}\n\n"
        f"Secure PDF Download (expires {expires_at.strftime('%Y-%m-%d %H:%M UTC')}):\n{download_url}\n\n"
        f"— SignalIntel (Turn Market Signals Into Business Intelligence.)"
    )
    html_body = (
        f"<p>Hello,</p>"
        f"<p>Your <strong>SignalIntel</strong> report <strong>{html.escape(report.report_title)}</strong> is ready.</p>"
        f"<p><strong>Reporting Period:</strong> {report.reporting_period_start.strftime('%Y-%m-%d')} to "
        f"{report.reporting_period_end.strftime('%Y-%m-%d')} ({html.escape(report.timezone)})</p>"
        f"<blockquote style='border-left:3px solid #0f766e;padding-left:12px;color:#334155;'>"
        f"{html.escape(summary_text)}</blockquote>"
        f'<p><a href="{download_url}">Download Secure PDF Report</a> '
        f"(link expires {expires_at.strftime('%Y-%m-%d %H:%M UTC')})</p>"
        f"<p style='font-size:12px;color:#64748b;'>SignalIntel — Turn Market Signals Into Business Intelligence.</p>"
    )

    attachments: list[tuple[str, bytes, str]] = []
    if delivery.delivery_method in ("pdf_attachment", "link_and_pdf") and report.pdf_storage_key:
        max_att = settings.report_email_max_attachment_mb * 1024 * 1024
        if report.file_size_bytes <= max_att:
            storage = get_report_storage(settings)
            if storage.exists(report.pdf_storage_key):
                pdf_data = storage.read_bytes(report.pdf_storage_key)
                fname = f"{sanitize_filename(report.report_title)}-v{report.version_number}.pdf"
                attachments.append((fname, pdf_data, "application/pdf"))

    now = datetime.now(UTC)
    delivery.attempt_count += 1
    delivery.last_attempt_at = now
    result = email_service.send(
        to_email=delivery.recipient_email,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        attachments=attachments or None,
    )
    delivery.provider = result.provider
    delivery.provider_message_id = result.message_id
    if result.accepted:
        # Honest status: 'sent' (accepted by SMTP/API), never falsely 'delivered' without webhook
        delivery.delivery_status = "sent"
        delivery.sent_at = now
        delivery.error_code = None
        delivery.error_message = None
    else:
        delivery.delivery_status = "failed"
        delivery.error_code = "email_dispatch_failed"
        delivery.error_message = (result.detail or "Email provider rejected message.")[:450]
    delivery.updated_at = now
    record_audit_event(
        db,
        action="report_email.sent" if result.accepted else "report_email.failed",
        resource_type="report_delivery",
        actor_user_id=None,
        organization_id=report.organization_id,
        resource_id=delivery.id,
        metadata={"report_id": str(report.id), "status": delivery.delivery_status},
    )
    db.commit()
    return delivery


def dispatch_report_to_recipients(
    db: Session,
    *,
    organization_id: uuid.UUID,
    report: Report,
    recipient_ids: list[uuid.UUID],
    schedule_id: uuid.UUID | None,
    settings: Settings,
    email_service: EmailService | None = None,
) -> list[ReportDelivery]:
    svc = email_service or get_email_service(settings)
    recipients = (
        db.execute(
            select(ReportRecipient).where(
                ReportRecipient.organization_id == organization_id,
                ReportRecipient.id.in_(recipient_ids),
                ReportRecipient.is_active.is_(True),
                ReportRecipient.is_verified.is_(True),
                ReportRecipient.unsubscribed_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    deliveries: list[ReportDelivery] = []
    now = datetime.now(UTC)
    for rec in recipients:
        idem_key = f"deliv:{report.id}:{rec.normalized_email}"
        existing = db.execute(
            select(ReportDelivery).where(
                ReportDelivery.organization_id == organization_id,
                ReportDelivery.idempotency_key == idem_key,
            )
        ).scalar_one_or_none()
        if existing is not None:
            deliveries.append(existing)
            continue

        method = (rec.delivery_preferences_json or {}).get("delivery_method", "link_and_pdf")
        deliv = ReportDelivery(
            organization_id=organization_id,
            report_id=report.id,
            schedule_id=schedule_id,
            recipient_id=rec.id,
            recipient_email=rec.email,
            delivery_method=method,
            provider=settings.email_provider,
            delivery_status="queued",
            attempt_count=0,
            idempotency_key=idem_key,
            created_at=now,
            updated_at=now,
        )
        db.add(deliv)
        db.flush()
        deliveries.append(
            _send_single_delivery(
                db, delivery=deliv, report=report, settings=settings, email_service=svc
            )
        )
    return deliveries


def list_deliveries(
    db: Session, *, tenant: TenantContext, report_id: uuid.UUID | None = None
) -> list[ReportDeliveryResponse]:
    stmt = select(ReportDelivery).where(ReportDelivery.organization_id == tenant.organization_id)
    if report_id:
        stmt = stmt.where(ReportDelivery.report_id == report_id)
    rows = db.execute(stmt.order_by(ReportDelivery.created_at.desc()).limit(100)).scalars().all()
    return [ReportDeliveryResponse.model_validate(r) for r in rows]


def get_delivery(
    db: Session, *, tenant: TenantContext, delivery_id: uuid.UUID
) -> ReportDeliveryResponse:
    row = db.execute(
        select(ReportDelivery).where(
            ReportDelivery.id == delivery_id,
            ReportDelivery.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundException("Report delivery record not found.")
    return ReportDeliveryResponse.model_validate(row)


def retry_delivery(
    db: Session,
    *,
    tenant: TenantContext,
    delivery_id: uuid.UUID,
    settings: Settings,
    email_service: EmailService | None = None,
) -> ReportDeliveryResponse:
    deliv = db.execute(
        select(ReportDelivery).where(
            ReportDelivery.id == delivery_id,
            ReportDelivery.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if deliv is None:
        raise NotFoundException("Report delivery record not found.")
    if deliv.delivery_status in ("sent", "delivered"):
        raise BadRequestException("Cannot retry a delivery that was already sent.")
    if deliv.attempt_count >= settings.report_email_max_retries:
        raise BadRequestException(
            f"Maximum email retry attempts ({settings.report_email_max_retries}) reached."
        )
    rep = db.execute(
        select(Report).where(
            Report.id == deliv.report_id, Report.organization_id == tenant.organization_id
        )
    ).scalar_one_or_none()
    if rep is None:
        raise NotFoundException("Associated report not found.")
    updated = _send_single_delivery(
        db,
        delivery=deliv,
        report=rep,
        settings=settings,
        email_service=email_service or get_email_service(settings),
    )
    return ReportDeliveryResponse.model_validate(updated)


# --- Analytics (M06.84) ---


def get_analytics_overview(
    db: Session, *, tenant: TenantContext, settings: Settings
) -> dict[str, Any]:
    org_id = tenant.organization_id
    status_rows = db.execute(
        select(Report.report_status, func.count(Report.id))
        .where(Report.organization_id == org_id)
        .group_by(Report.report_status)
    ).all()
    by_status = {st: int(cnt) for st, cnt in status_rows}
    total_reports = sum(by_status.values())

    last_report = (
        db.execute(
            select(Report)
            .where(Report.organization_id == org_id, Report.report_status == "ready")
            .order_by(Report.generated_at.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    next_sched = (
        db.execute(
            select(ReportSchedule)
            .where(
                ReportSchedule.organization_id == org_id,
                ReportSchedule.enabled.is_(True),
                ReportSchedule.status == "active",
                ReportSchedule.next_run_at.is_not(None),
            )
            .order_by(ReportSchedule.next_run_at.asc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    usage = get_workspace_reporting_usage(db, organization_id=org_id, settings=settings)

    return {
        "total_reports": total_reports,
        "ready_reports": by_status.get("ready", 0),
        "pending_reports": by_status.get("queued", 0) + by_status.get("generating", 0),
        "failed_reports": by_status.get("failed", 0),
        "archived_reports": by_status.get("archived", 0),
        "last_generated_report": (
            ReportResponse.model_validate(last_report).model_dump(mode="json")
            if last_report
            else None
        ),
        "next_scheduled_report": (
            ReportScheduleResponse.model_validate(next_sched).model_dump(mode="json")
            if next_sched
            else None
        ),
        "entitlement_and_usage": usage,
    }


def get_analytics_delivery(db: Session, *, tenant: TenantContext) -> dict[str, Any]:
    rows = db.execute(
        select(ReportDelivery.delivery_status, func.count(ReportDelivery.id))
        .where(ReportDelivery.organization_id == tenant.organization_id)
        .group_by(ReportDelivery.delivery_status)
    ).all()
    by_status = {st: int(cnt) for st, cnt in rows}
    return {
        "total_deliveries": sum(by_status.values()),
        "by_status": by_status,
    }


def get_analytics_schedules(db: Session, *, tenant: TenantContext) -> dict[str, Any]:
    rows = db.execute(
        select(ReportSchedule.status, func.count(ReportSchedule.id))
        .where(ReportSchedule.organization_id == tenant.organization_id)
        .group_by(ReportSchedule.status)
    ).all()
    by_status = {st: int(cnt) for st, cnt in rows}
    return {
        "total_schedules": sum(by_status.values()),
        "by_status": by_status,
    }
