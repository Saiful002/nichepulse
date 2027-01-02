"""Structured JSON logging with request ID propagation and secret redaction (M08.18)."""

import contextvars
import json
import logging
import os
import re
import sys
from datetime import UTC, datetime

request_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

_SECRET_PATTERNS = (
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    re.compile(r"\b(AIza[0-9A-Za-z\-_]{20,})\b"),
    re.compile(r"\b(pdl_(?:sdbx|live)_apikey_[0-9A-Za-z\-_]{10,})\b"),
    re.compile(r"\b(pdl_ntfset_[0-9A-Za-z\-_]{10,})\b"),
    re.compile(r"\b(sk_(?:test|live)_[0-9A-Za-z]{10,})\b"),
    re.compile(r"\b(whsec_[0-9A-Za-z]{10,})\b"),
    re.compile(r"\b(re_[0-9A-Za-z_]{10,})\b"),
)


def redact_secrets(text: str) -> str:
    """Redact credential-like tokens before emitting log lines."""
    redacted = text
    for pattern in _SECRET_PATTERNS:
        if pattern.groups and "Bearer" in pattern.pattern:
            redacted = pattern.sub(r"\1[REDACTED]", redacted)
        else:
            redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


class RequestIDFilter(logging.Filter):
    """Attach the current request ID from contextvars to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get()
        return True


class StructuredJsonFormatter(logging.Formatter):
    """Format log records as single-line JSON objects with redacted messages."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "service": "signalintel-api",
            "environment": os.getenv("APP_ENV", "development"),
            "request_id": getattr(record, "request_id", "-"),
            "module": record.module,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
        }
        if record.exc_info:
            payload["exception"] = redact_secrets(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def configure_logging(log_level: str = "INFO") -> None:
    """Configure root and uvicorn loggers to emit structured JSON logs."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(StructuredJsonFormatter())
    handler.addFilter(RequestIDFilter())

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(log_level.upper())

    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uv_logger = logging.getLogger(logger_name)
        uv_logger.handlers.clear()
        uv_logger.addHandler(handler)
        uv_logger.propagate = False
