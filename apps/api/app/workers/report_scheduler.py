"""Recurring report scheduler for SignalIntel Milestone 06 (M06.39-M06.47).

Uses SECURITY DEFINER helper scheduler_list_due_report_schedules() on PostgreSQL,
then opens a strictly tenant-scoped RLS session per due schedule and enforces
deterministic schedule_execution_key idempotency to prevent duplicate reports.
"""

from __future__ import annotations

import logging
import signal
import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import select, text

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.session import get_session_factory
from app.db.tenant_context import set_tenant_context
from app.models.reporting import ReportSchedule
from app.schemas.reporting import ReportCreateRequest, ReportPeriodInput
from app.services.reporting_service import compute_next_run_at, create_report

logger = logging.getLogger(__name__)
_SHUTDOWN = False


def _handle_signal(signum: int, _frame: object) -> None:
    global _SHUTDOWN
    logger.info("Report scheduler received signal %s; exiting cleanly.", signum)
    _SHUTDOWN = True


def enqueue_due_scheduled_reports(settings: Settings) -> int:
    if not settings.report_engine_enabled:
        return 0

    db = get_session_factory()()
    enqueued = 0
    try:
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            rows = db.execute(
                text(
                    "SELECT schedule_id, organization_id FROM scheduler_list_due_report_schedules();"
                )
            ).all()
        else:
            now = datetime.now(UTC)
            rows = [
                (s.id, s.organization_id)
                for s in db.execute(
                    select(ReportSchedule).where(
                        ReportSchedule.enabled.is_(True),
                        ReportSchedule.status == "active",
                        ReportSchedule.next_run_at.is_not(None),
                        ReportSchedule.next_run_at <= now,
                    )
                )
                .scalars()
                .all()
            ]

        now = datetime.now(UTC)
        for sched_id, org_id in rows:
            sub_db = get_session_factory()()
            try:
                set_tenant_context(sub_db, organization_id=org_id, user_id=None)
                sched = sub_db.execute(
                    select(ReportSchedule).where(
                        ReportSchedule.id == sched_id,
                        ReportSchedule.organization_id == org_id,
                    )
                ).scalar_one_or_none()
                if sched is None or not sched.enabled or sched.status != "active":
                    continue

                slot_dt = sched.next_run_at or now
                exec_key = f"sched:{sched.id}:{slot_dt.strftime('%Y%m%dT%H%M')}"
                cfg = sched.schedule_configuration_json or {}
                rec_cfg = sched.recipient_configuration_json or {}
                preset = (
                    "calendar_month" if sched.schedule_frequency == "monthly" else "previous_7_days"
                )

                payload = ReportCreateRequest(
                    report_title=f"{sched.schedule_name} ({now.strftime('%Y-%m-%d')})",
                    report_type=sched.report_type,
                    template_id=sched.template_id,
                    market_id=sched.market_id,
                    competitor_ids=[uuid.UUID(c) for c in cfg.get("competitor_ids", [])],
                    categories=list(cfg.get("categories", [])),
                    period=ReportPeriodInput(preset=preset),
                    timezone=sched.timezone,
                    auto_generate=True,
                    deliver_to_recipient_ids=(
                        [uuid.UUID(r) for r in rec_cfg.get("recipient_ids", [])]
                        if rec_cfg.get("auto_deliver", True)
                        else []
                    ),
                )

                _, job = create_report(
                    sub_db,
                    organization_id=org_id,
                    actor_user_id=sched.created_by_user_id,
                    payload=payload,
                    settings=settings,
                    schedule_id=sched.id,
                    schedule_execution_key=exec_key,
                    job_type="scheduled",
                    enqueue=True,
                )

                set_tenant_context(sub_db, organization_id=org_id, user_id=None)
                sched_upd = sub_db.execute(
                    select(ReportSchedule).where(ReportSchedule.id == sched_id)
                ).scalar_one_or_none()
                if sched_upd is not None:
                    sched_upd.last_run_at = now
                    sched_upd.last_status = "queued" if job else "deduplicated"
                    if sched_upd.schedule_frequency == "one_time":
                        sched_upd.status = "completed"
                        sched_upd.enabled = False
                        sched_upd.next_run_at = None
                    else:
                        sched_upd.next_run_at = compute_next_run_at(
                            frequency=sched_upd.schedule_frequency,
                            config=cfg,
                            tz_name=sched_upd.timezone,
                            after_utc=now,
                        )
                    sched_upd.updated_at = now
                    sub_db.commit()

                if job is not None:
                    enqueued += 1
            except Exception as exc:
                logger.warning(
                    "Report scheduler skipped schedule=%s (%s)", sched_id, type(exc).__name__
                )
            finally:
                sub_db.close()
        return enqueued
    finally:
        db.close()


def run_report_scheduler_loop() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    logger.info(
        "Starting SignalIntel Report Scheduler (interval=%ss)",
        settings.report_scheduler_interval_seconds,
    )
    while not _SHUTDOWN:
        try:
            count = enqueue_due_scheduled_reports(settings)
            if count:
                logger.info("Scheduled %s due report job(s).", count)
        except Exception as exc:
            logger.warning("Report scheduler tick error (%s).", type(exc).__name__)

        for _ in range(settings.report_scheduler_interval_seconds):
            if _SHUTDOWN:
                break
            time.sleep(1)

    logger.info("SignalIntel Report Scheduler shut down cleanly.")


if __name__ == "__main__":
    run_report_scheduler_loop()
