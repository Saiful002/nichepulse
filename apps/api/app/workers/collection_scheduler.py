"""Recurring collection scheduler for SignalIntel Milestone 04 (M04.10, M04.12).

Runs outside FastAPI as a dedicated scheduler process. Checks enabled approved source
subscriptions against their configured frequency (daily / weekly) and queues eligible
collection jobs while strictly respecting source governance and tenant RLS.
"""

from __future__ import annotations

import logging
import signal
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text

from app.core.config import Settings, get_settings
from app.core.exceptions import BadRequestException, ConflictException
from app.core.logging import configure_logging
from app.db.session import get_session_factory
from app.db.tenant_context import set_tenant_context
from app.models.data_collection import CollectionJob
from app.schemas.data_collection import CollectionJobCreateRequest
from app.services.collection_service import create_collection_job

logger = logging.getLogger(__name__)
_SHUTDOWN = False


def _handle_signal(signum: int, _frame: object) -> None:
    global _SHUTDOWN
    logger.info("Collection scheduler received signal %s; exiting cleanly.", signum)
    _SHUTDOWN = True


def enqueue_due_scheduled_collections(settings: Settings) -> int:
    """Inspect active approved subscriptions and enqueue due scheduled collection jobs."""
    if not settings.collection_engine_enabled:
        return 0

    db = get_session_factory()()
    enqueued = 0
    try:
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            rows = db.execute(
                text(
                    "SELECT subscription_id, organization_id, competitor_id, data_source_id, "
                    "desired_frequency FROM scheduler_list_active_source_subscriptions();"
                )
            ).all()
        else:
            rows = []

        now = datetime.now(UTC)
        for _sub_id, org_id, comp_id, src_id, freq in rows:
            interval = timedelta(days=1 if freq == "daily" else 7)
            sub_db = get_session_factory()()
            try:
                set_tenant_context(sub_db, organization_id=org_id, user_id=None)
                last_job = (
                    sub_db.execute(
                        select(CollectionJob)
                        .where(
                            CollectionJob.organization_id == org_id,
                            CollectionJob.competitor_id == comp_id,
                            CollectionJob.source_id == src_id,
                        )
                        .order_by(CollectionJob.created_at.desc())
                        .limit(1)
                    )
                    .scalars()
                    .first()
                )
                if last_job is not None:
                    if last_job.status in ("queued", "running"):
                        continue
                    ref_time = last_job.completed_at or last_job.created_at
                    ref_utc = ref_time if ref_time.tzinfo else ref_time.replace(tzinfo=UTC)
                    if (now - ref_utc) < interval:
                        continue

                create_collection_job(
                    sub_db,
                    organization_id=org_id,
                    actor_user_id=None,
                    payload=CollectionJobCreateRequest(
                        competitor_id=comp_id,
                        source_id=src_id,
                        job_type="scheduled",
                    ),
                    settings=settings,
                    enqueue=True,
                )
                enqueued += 1
            except (BadRequestException, ConflictException):
                continue
            except Exception as exc:
                logger.warning(
                    "Scheduler skipped org=%s src=%s (%s)", org_id, src_id, type(exc).__name__
                )
            finally:
                sub_db.close()

        return enqueued
    finally:
        db.close()


def run_scheduler_loop() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    logger.info(
        "Starting SignalIntel Collection Scheduler (interval=%ss)",
        settings.collection_scheduler_interval_seconds,
    )
    while not _SHUTDOWN:
        try:
            count = enqueue_due_scheduled_collections(settings)
            if count:
                logger.info("Scheduled %s due collection job(s).", count)
        except Exception as exc:
            logger.warning("Scheduler tick error (%s).", type(exc).__name__)

        for _ in range(settings.collection_scheduler_interval_seconds):
            if _SHUTDOWN:
                break
            time.sleep(1)

    logger.info("SignalIntel Collection Scheduler shut down cleanly.")


if __name__ == "__main__":
    run_scheduler_loop()
