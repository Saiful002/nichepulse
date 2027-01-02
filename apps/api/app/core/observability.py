"""Optional Sentry observability initialization for SignalIntel API (M08.18)."""

from __future__ import annotations

import logging

from app.core.config import Settings

logger = logging.getLogger(__name__)


def init_observability(settings: Settings) -> bool:
    """Initialize Sentry error & performance monitoring when SENTRY_DSN is configured."""
    dsn = settings.sentry_dsn.strip()
    if not dsn:
        return False
    try:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration

        sentry_sdk.init(
            dsn=dsn,
            environment=settings.app_env,
            release=f"signalintel-api@{settings.app_version}",
            traces_sample_rate=settings.sentry_traces_sample_rate,
            send_default_pii=False,
            integrations=[FastApiIntegration(), SqlalchemyIntegration()],
        )
        logger.info("Sentry observability initialized for env=%s", settings.app_env)
        return True
    except ImportError:
        logger.warning("SENTRY_DSN is set but sentry-sdk is not installed; skipping Sentry init.")
        return False
    except Exception as exc:
        logger.warning("Sentry initialization failed safely: %s", exc)
        return False
