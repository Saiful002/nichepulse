"""Safe connectivity checks for PostgreSQL and Redis."""

import contextlib
import logging
import time

import redis
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.session import get_engine
from app.schemas.common import DependencyStatus

logger = logging.getLogger(__name__)


def check_postgres_health(settings: Settings) -> DependencyStatus:
    """Verify PostgreSQL connectivity without leaking credentials or tracebacks."""
    started_at = time.perf_counter()
    try:
        engine = get_engine()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - started_at) * 1000, 2)
        return DependencyStatus(status="healthy", latency_ms=latency_ms)
    except SQLAlchemyError as exc:
        logger.warning("PostgreSQL readiness check failed: %s", exc.__class__.__name__)
        return DependencyStatus(status="unhealthy", detail="Database connection unavailable.")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Unexpected error during PostgreSQL readiness check: %s", type(exc).__name__)
        return DependencyStatus(status="unhealthy", detail="Database connection unavailable.")


def check_redis_health(settings: Settings) -> DependencyStatus:
    """Verify Redis connectivity without leaking credentials or tracebacks."""
    started_at = time.perf_counter()
    client: redis.Redis | None = None
    try:
        client = redis.Redis.from_url(
            settings.redis_url,
            socket_connect_timeout=settings.health_check_timeout_seconds,
            socket_timeout=settings.health_check_timeout_seconds,
        )
        pong = client.ping()
        if not pong:
            return DependencyStatus(status="unhealthy", detail="Redis did not acknowledge ping.")
        latency_ms = round((time.perf_counter() - started_at) * 1000, 2)
        return DependencyStatus(status="healthy", latency_ms=latency_ms)
    except redis.RedisError as exc:
        logger.warning("Redis readiness check failed: %s", exc.__class__.__name__)
        return DependencyStatus(status="unhealthy", detail="Redis connection unavailable.")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Unexpected error during Redis readiness check: %s", type(exc).__name__)
        return DependencyStatus(status="unhealthy", detail="Redis connection unavailable.")
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()
