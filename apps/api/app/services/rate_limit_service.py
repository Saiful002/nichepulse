"""Redis-backed rate limiting with trusted-proxy IP extraction."""

import contextlib
import logging

import redis
from fastapi import Request

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableException, TooManyRequestsException

logger = logging.getLogger(__name__)


def extract_client_ip(request: Request, settings: Settings) -> str:
    """Resolve client IP safely, trusting X-Forwarded-For only from configured proxies."""
    direct_ip = request.client.host if request.client else "unknown"
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for and direct_ip in settings.trusted_proxies_set:
        first_hop = forwarded_for.split(",")[0].strip()
        if first_hop:
            return first_hop
    return direct_ip


def enforce_rate_limit(
    *,
    key: str,
    limit: int,
    window_seconds: int,
    settings: Settings,
) -> None:
    """Increment Redis rate-limit counter and raise HTTP 429 when exceeded."""
    if not settings.auth_rate_limit_enabled:
        return

    client: redis.Redis | None = None
    try:
        client = redis.Redis.from_url(
            settings.redis_url,
            socket_connect_timeout=settings.health_check_timeout_seconds,
            socket_timeout=settings.health_check_timeout_seconds,
        )
        redis_key = f"np:rl:{key}"
        current = client.incr(redis_key)
        if current == 1:
            client.expire(redis_key, window_seconds)
        if current > limit:
            ttl = client.ttl(redis_key)
            retry_after = ttl if isinstance(ttl, int) and ttl > 0 else window_seconds
            raise TooManyRequestsException(
                message="Too many requests. Please wait before trying again.",
                retry_after=retry_after,
            )
    except TooManyRequestsException:
        raise
    except redis.RedisError as exc:
        logger.warning("Redis rate limiter unavailable: %s", exc.__class__.__name__)
        if settings.is_production and settings.rate_limit_fail_closed_in_prod:
            raise ServiceUnavailableException(
                "Authentication rate-limiting service is temporarily unavailable."
            ) from exc
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()
