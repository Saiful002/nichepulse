"""Durable Redis-backed worker for SignalIntel Milestone 04 Data Collection jobs (M04.39-42)."""

from __future__ import annotations

import json
import logging
import signal
import time
import uuid

from redis import Redis

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import get_session_factory
from app.db.tenant_context import set_tenant_context
from app.services.collection_service import (
    COLLECTION_PROCESSING_KEY,
    COLLECTION_QUEUE_KEY,
    execute_collection_job,
)

logger = logging.getLogger(__name__)
_SHUTDOWN = False


def _handle_signal(signum: int, _frame: object) -> None:
    global _SHUTDOWN
    logger.info("Collection worker received signal %s; finishing current job and exiting.", signum)
    _SHUTDOWN = True


def _recover_stale_items(redis_client: Redis) -> int:
    recovered = 0
    while True:
        raw = redis_client.rpoplpush(COLLECTION_PROCESSING_KEY, COLLECTION_QUEUE_KEY)
        if raw is None:
            break
        recovered += 1
    if recovered:
        logger.info("Recovered %s interrupted collection job(s) back to queue.", recovered)
    return recovered


def process_one_collection_envelope(raw_payload: bytes | str) -> bool:
    settings = get_settings()
    text = raw_payload.decode("utf-8") if isinstance(raw_payload, bytes) else raw_payload
    envelope = json.loads(text)
    job_id = uuid.UUID(envelope["job_id"])
    org_id = uuid.UUID(envelope["organization_id"])

    db = get_session_factory()()
    try:
        set_tenant_context(db, organization_id=org_id, user_id=None)
        execute_collection_job(db, job_id=job_id, settings=settings)
        return True
    except Exception as exc:
        logger.exception("Collection worker failed job %s: %s", job_id, type(exc).__name__)
        return False
    finally:
        db.close()


def run_collection_worker_loop() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    logger.info("Starting SignalIntel Data Collection Worker (queue=%s)", COLLECTION_QUEUE_KEY)

    redis_client = Redis.from_url(settings.redis_url, socket_connect_timeout=5, socket_timeout=10)
    _recover_stale_items(redis_client)

    while not _SHUTDOWN:
        try:
            raw = redis_client.brpoplpush(
                COLLECTION_QUEUE_KEY, COLLECTION_PROCESSING_KEY, timeout=3
            )
            if raw is None:
                continue
            try:
                process_one_collection_envelope(raw)
            finally:
                redis_client.lrem(COLLECTION_PROCESSING_KEY, 1, raw)
        except Exception as exc:
            if _SHUTDOWN:
                break
            logger.warning(
                "Collection worker Redis error (%s); retrying in 3s.", type(exc).__name__
            )
            time.sleep(3)

    redis_client.close()
    logger.info("SignalIntel Data Collection Worker shut down cleanly.")


if __name__ == "__main__":
    run_collection_worker_loop()
