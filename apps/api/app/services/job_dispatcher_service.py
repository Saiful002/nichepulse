"""Unified durable job dispatcher (Redis, Upstash QStash for Vercel, and inline)."""

from __future__ import annotations

import json
import logging
import uuid
from typing import Any, Literal

import httpx
import redis

from app.core.config import Settings

logger = logging.getLogger(__name__)

JobType = Literal["discovery", "collection", "intelligence", "report", "billing_reconcile"]

_REDIS_QUEUE_MAP: dict[str, str] = {
    "discovery": "signalintel:discovery:queue",
    "collection": "signalintel:collection:queue",
    "intelligence": "signalintel:intelligence:queue",
    "report": "signalintel:report:queue",
    "billing_reconcile": "signalintel:billing:queue",
}


class JobDispatchResult:
    def __init__(
        self,
        *,
        mode: str,
        dispatched: bool,
        reference_id: str | None = None,
        detail: str = "",
    ) -> None:
        self.mode = mode
        self.dispatched = dispatched
        self.reference_id = reference_id
        self.detail = detail

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "dispatched": self.dispatched,
            "reference_id": self.reference_id,
            "detail": self.detail,
        }


def dispatch_job(
    settings: Settings,
    *,
    job_type: JobType,
    job_id: uuid.UUID | str,
    organization_id: uuid.UUID | str,
    idempotency_key: str | None = None,
    retries: int = 3,
    http_client: httpx.Client | None = None,
) -> JobDispatchResult:
    """Dispatch a background job using the configured durable transport."""
    payload = {
        "job_type": job_type,
        "job_id": str(job_id),
        "organization_id": str(organization_id),
        "idempotency_key": idempotency_key or f"{job_type}:{job_id}",
    }

    if settings.job_dispatch_mode == "qstash":
        if not settings.qstash_token.strip():
            logger.error("QSTASH_TOKEN is missing while JOB_DISPATCH_MODE=qstash")
            return JobDispatchResult(
                mode="qstash", dispatched=False, detail="QSTASH_TOKEN not configured"
            )
        target_url = f"{settings.backend_url.rstrip('/')}/api/v1/internal/jobs/execute"
        publish_url = f"{settings.qstash_url.rstrip('/')}/{target_url}"
        headers = {
            "Authorization": f"Bearer {settings.qstash_token.strip()}",
            "Content-Type": "application/json",
            "Upstash-Retries": str(max(0, min(retries, 5))),
            "Upstash-Forward-X-Internal-Job-Secret": settings.effective_internal_job_secret,
            "Upstash-Deduplication-Id": payload["idempotency_key"][:128],
        }
        try:
            if http_client is not None:
                resp = http_client.post(publish_url, json=payload, headers=headers)
            else:
                resp = httpx.post(publish_url, json=payload, headers=headers, timeout=15.0)
            if resp.status_code >= 400:
                logger.error(
                    "QStash publish failed (%s) for %s:%s", resp.status_code, job_type, job_id
                )
                return JobDispatchResult(
                    mode="qstash",
                    dispatched=False,
                    detail=f"QStash error {resp.status_code}",
                )
            msg_id = str((resp.json() or {}).get("messageId") or "")
            return JobDispatchResult(mode="qstash", dispatched=True, reference_id=msg_id)
        except Exception as exc:
            logger.error("QStash dispatch exception for %s:%s: %s", job_type, job_id, exc)
            return JobDispatchResult(mode="qstash", dispatched=False, detail=str(exc))

    if settings.job_dispatch_mode == "redis":
        queue_name = _REDIS_QUEUE_MAP[job_type]
        try:
            client = redis.Redis.from_url(
                settings.redis_url,
                decode_responses=True,
                socket_connect_timeout=settings.redis_socket_timeout_seconds,
                socket_timeout=settings.redis_socket_timeout_seconds,
            )
            client.rpush(queue_name, json.dumps(payload))
            return JobDispatchResult(mode="redis", dispatched=True, reference_id=queue_name)
        except Exception as exc:
            logger.warning("Redis enqueue failed for %s:%s: %s", job_type, job_id, exc)
            return JobDispatchResult(mode="redis", dispatched=False, detail=str(exc))

    return JobDispatchResult(mode="inline", dispatched=True, detail="Handled in-process")
