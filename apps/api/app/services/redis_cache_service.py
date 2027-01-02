"""Resilient Redis cache, lock, and namespace helper for managed Redis / Upstash (M08.07)."""

from __future__ import annotations

import json
import logging
from typing import Any

import redis

from app.core.config import Settings

logger = logging.getLogger(__name__)


class RedisCacheService:
    """Namespaced, timeout-bounded Redis client with documented fail-safe degradation."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.prefix = f"{settings.redis_key_prefix}:{settings.app_env}"

    def _client(self) -> redis.Redis:
        return redis.Redis.from_url(
            self.settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=self.settings.redis_socket_timeout_seconds,
            socket_timeout=self.settings.redis_socket_timeout_seconds,
            retry_on_timeout=True,
        )

    def key(self, namespace: str, identifier: str) -> str:
        return f"{self.prefix}:{namespace}:{identifier}"

    def get_json(self, namespace: str, identifier: str) -> Any | None:
        try:
            raw = self._client().get(self.key(namespace, identifier))
            if raw is None:
                return None
            return json.loads(raw)
        except Exception as exc:
            logger.warning("Redis cache get failed (degrading gracefully): %s", exc)
            return None

    def set_json(self, namespace: str, identifier: str, value: Any, *, ttl_seconds: int) -> bool:
        try:
            self._client().setex(
                self.key(namespace, identifier),
                ttl_seconds,
                json.dumps(value, default=str),
            )
            return True
        except Exception as exc:
            logger.warning("Redis cache set failed (degrading gracefully): %s", exc)
            return False

    def delete(self, namespace: str, identifier: str) -> bool:
        try:
            self._client().delete(self.key(namespace, identifier))
            return True
        except Exception as exc:
            logger.warning("Redis cache delete failed: %s", exc)
            return False

    def acquire_lock(self, lock_name: str, *, ttl_seconds: int = 300) -> bool:
        """Acquire a short-lived distributed lock (NX + EX) to prevent overlapping schedule runs."""
        try:
            return bool(
                self._client().set(
                    self.key("lock", lock_name),
                    "1",
                    nx=True,
                    ex=ttl_seconds,
                )
            )
        except Exception as exc:
            logger.warning("Redis lock acquire failed for %s: %s", lock_name, exc)
            return False

    def release_lock(self, lock_name: str) -> None:
        try:
            self._client().delete(self.key("lock", lock_name))
        except Exception as exc:
            logger.warning("Redis lock release failed for %s: %s", lock_name, exc)
