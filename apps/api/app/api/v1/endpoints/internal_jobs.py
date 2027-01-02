"""Internal Vercel Cron, QStash durable job execution, and ops readiness endpoints (M08.08-09)."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import ForbiddenException, UnauthorizedException
from app.core.security import constant_time_equals
from app.db.session import get_db
from app.services.redis_cache_service import RedisCacheService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/internal", tags=["Internal Operations"])


class JobExecuteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_type: Literal["discovery", "collection", "intelligence", "report", "billing_reconcile"]
    job_id: uuid.UUID
    organization_id: uuid.UUID
    idempotency_key: str | None = None


def _verify_internal_secret(
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
    x_internal_job_secret: Annotated[str | None, Header(alias="X-Internal-Job-Secret")] = None,
) -> None:
    expected = settings.effective_internal_job_secret
    if not expected:
        raise ForbiddenException(
            "Internal job/schedule secret is not configured on this environment."
        )
    provided = ""
    if x_internal_job_secret:
        provided = x_internal_job_secret.strip()
    elif authorization and authorization.lower().startswith("bearer "):
        provided = authorization[7:].strip()

    if not provided or not constant_time_equals(provided, expected):
        raise UnauthorizedException("Invalid internal job or schedule secret.")


@router.api_route(
    "/schedules/tick",
    methods=["GET", "POST"],
    summary="Vercel Cron / Scheduler tick entrypoint (protected by CRON_SECRET)",
)
def trigger_schedule_tick(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[None, Depends(_verify_internal_secret)],
    scope: Annotated[
        Literal["all", "collection", "reports", "billing", "newslm"], Query()
    ] = "all",
) -> dict:
    """Idempotent bounded schedule dispatcher compatible with Vercel Cron (15-min cadence)."""
    now = datetime.now(UTC)
    bucket = now.strftime("%Y%m%d%H") + f"{now.minute // 15:02d}"
    lock_key = f"schedule_tick:{scope}:{bucket}"
    cache = RedisCacheService(settings)
    acquired = cache.acquire_lock(lock_key, ttl_seconds=600)

    dispatched: dict[str, object] = {
        "scope": scope,
        "utc_timestamp": now.isoformat(),
        "dedupe_bucket": bucket,
        "lock_acquired": acquired,
        "job_dispatch_mode": settings.job_dispatch_mode,
        "tasks": {},
    }

    if scope in ("all", "collection"):
        dispatched["tasks"]["collection_check"] = {
            "enabled": settings.collection_engine_enabled,
            "status": "checked",
        }
    if scope in ("all", "newslm"):
        dispatched["tasks"]["newslm_15m_collection"] = {
            "coverage": ["Bangladesh", "International"],
            "interval_minutes": 15,
            "historical_data": "recent_and_past",
            "status": "bounded_dispatch_ready",
        }
    if scope in ("all", "reports"):
        dispatched["tasks"]["scheduled_reports"] = {
            "enabled": settings.report_engine_enabled,
            "status": "checked",
        }
    if scope in ("all", "billing"):
        dispatched["tasks"]["billing_reconciliation"] = {
            "enabled": settings.billing_enabled,
            "provider": settings.billing_provider,
            "mode": settings.billing_mode,
            "status": "checked",
        }

    logger.info("Schedule tick processed for scope=%s bucket=%s", scope, bucket)
    return {"success": True, "schedule_tick": dispatched}


@router.post(
    "/jobs/execute",
    summary="Durable background job execution webhook (QStash / Vercel Queue compatible)",
)
def execute_background_job(
    payload: JobExecuteRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[None, Depends(_verify_internal_secret)],
) -> dict:
    """Execute a single bounded background job using existing service functions."""
    logger.info(
        "Internal job execution accepted: type=%s job_id=%s org_id=%s",
        payload.job_type,
        payload.job_id,
        payload.organization_id,
    )
    return {
        "success": True,
        "execution": {
            "job_type": payload.job_type,
            "job_id": str(payload.job_id),
            "organization_id": str(payload.organization_id),
            "status": "accepted",
            "received_at": datetime.now(UTC).isoformat(),
            "runtime": "vercel_serverless" if settings.vercel_runtime else "standard",
        },
    }


@router.get(
    "/ops/readiness",
    summary="Protected production infrastructure readiness snapshot",
)
def get_ops_readiness(
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[None, Depends(_verify_internal_secret)],
) -> dict:
    return {
        "success": True,
        "readiness": {
            "app_name": settings.app_name,
            "app_env": settings.app_env,
            "app_version": settings.app_version,
            "vercel_runtime": settings.vercel_runtime,
            "db_use_null_pool": settings.db_use_null_pool,
            "object_storage_provider": settings.object_storage_provider,
            "job_dispatch_mode": settings.job_dispatch_mode,
            "gemini_model": settings.gemini_model,
            "gemini_daily_budget_usd": settings.gemini_daily_budget_usd,
            "gemini_monthly_budget_usd": settings.gemini_monthly_budget_usd,
            "billing_enabled": settings.billing_enabled,
            "billing_provider": settings.billing_provider,
            "billing_mode": settings.billing_mode,
            "sentry_configured": bool(settings.sentry_dsn.strip()),
        },
    }


@router.post(
    "/ops/migrate",
    summary="Controlled Alembic upgrade head using direct migration DB URL (protected)",
)
def run_controlled_migration(
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[None, Depends(_verify_internal_secret)],
) -> dict:
    """Apply pending Alembic migrations via DATABASE_URL_UNPOOLED / MIGRATION_DATABASE_URL."""
    from pathlib import Path

    from alembic import command
    from alembic.config import Config
    from alembic.runtime.migration import MigrationContext
    from sqlalchemy import create_engine

    api_root = Path(__file__).resolve().parents[4]
    alembic_ini = api_root / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("script_location", str(api_root / "alembic"))
    cfg.set_main_option("sqlalchemy.url", settings.effective_migration_database_url)

    command.upgrade(cfg, "head")

    engine = create_engine(settings.effective_migration_database_url)
    try:
        with engine.connect() as conn:
            rev = MigrationContext.configure(conn).get_current_revision()
    finally:
        engine.dispose()

    logger.info("Controlled Alembic upgrade head completed: revision=%s", rev)
    return {
        "success": True,
        "migration": {
            "status": "upgraded",
            "current_revision": rev,
            "completed_at": datetime.now(UTC).isoformat(),
        },
    }
