"""Automated tests for Milestone 01 foundation endpoints, middleware, DB, Redis, and config."""

import json
import logging
import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI, Query
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.core.exceptions import BadRequestException
from app.core.logging import RequestIDFilter, StructuredJsonFormatter
from app.db.health import check_postgres_health, check_redis_health
from app.schemas.common import DependencyStatus


def test_application_startup_and_docs(client: TestClient) -> None:
    """Application starts cleanly and exposes OpenAPI documentation."""
    docs_response = client.get("/docs")
    openapi_response = client.get("/openapi.json")

    assert docs_response.status_code == 200
    assert openapi_response.status_code == 200
    assert openapi_response.json()["info"]["title"] == "SignalIntel API"
    assert openapi_response.json()["info"]["version"] == "0.1.0"


def test_health_endpoint(client: TestClient) -> None:
    """GET /api/v1/health returns the exact required liveness payload."""
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "application": "SignalIntel",
        "version": "0.1.0",
        "status": "healthy",
    }
    assert "X-Request-ID" in response.headers


def test_readiness_endpoint_all_healthy(client: TestClient) -> None:
    """GET /api/v1/health/ready returns 200 when both PostgreSQL and Redis are healthy."""
    with (
        patch(
            "app.api.v1.endpoints.health.check_postgres_health",
            return_value=DependencyStatus(status="healthy", latency_ms=1.2),
        ),
        patch(
            "app.api.v1.endpoints.health.check_redis_health",
            return_value=DependencyStatus(status="healthy", latency_ms=0.8),
        ),
    ):
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["status"] == "ready"
    assert body["checks"]["postgres"]["status"] == "healthy"
    assert body["checks"]["redis"]["status"] == "healthy"


def test_readiness_endpoint_degraded_when_dependency_unavailable(client: TestClient) -> None:
    """GET /api/v1/health/ready returns 503 and hides credentials/traces when a dependency fails."""
    with (
        patch(
            "app.api.v1.endpoints.health.check_postgres_health",
            return_value=DependencyStatus(
                status="unhealthy", detail="Database connection unavailable."
            ),
        ),
        patch(
            "app.api.v1.endpoints.health.check_redis_health",
            return_value=DependencyStatus(status="healthy", latency_ms=0.9),
        ),
    ):
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["success"] is False
    assert body["status"] == "degraded"
    assert body["checks"]["postgres"]["status"] == "unhealthy"
    assert "CHANGE_ME" not in response.text
    assert "Traceback" not in response.text


def test_postgres_connectivity_healthy_and_safe_failure(
    test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SQLAlchemy health check succeeds on isolated DB and fails safely when unreachable."""
    monkeypatch.setenv("DATABASE_URL", test_settings.database_url)
    healthy_result = check_postgres_health(test_settings)
    assert healthy_result.status == "healthy"
    assert healthy_result.latency_ms is not None

    with patch("app.db.health.get_engine", side_effect=RuntimeError("password=super_secret_pw")):
        failed_result = check_postgres_health(test_settings)
    assert failed_result.status == "unhealthy"
    assert "super_secret_pw" not in (failed_result.detail or "")


def test_redis_connectivity_healthy_and_safe_failure(test_settings: Settings) -> None:
    """Redis health check succeeds when ping returns True and handles unreachable Redis safely."""
    mock_client = MagicMock()
    mock_client.ping.return_value = True

    with patch("app.db.health.redis.Redis.from_url", return_value=mock_client):
        healthy_result = check_redis_health(test_settings)

    assert healthy_result.status == "healthy"
    assert healthy_result.latency_ms is not None
    mock_client.close.assert_called_once()

    # Unreachable port (6399) should return unhealthy cleanly without crashing
    failed_result = check_redis_health(test_settings)
    assert failed_result.status == "unhealthy"
    assert failed_result.detail == "Redis connection unavailable."


def test_request_id_middleware_generation_passthrough_and_sanitization(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    """Request ID middleware generates UUIDs, preserves safe IDs, rejects unsafe IDs, and logs."""
    # 1. Missing header -> generates valid UUIDv4
    res_generated = client.get("/api/v1/health")
    generated_id = res_generated.headers.get("X-Request-ID")
    assert generated_id is not None
    uuid.UUID(generated_id)

    # 2. Safe incoming header -> preserved in response and structured log record
    safe_id = "req-trace_123.abc"
    with caplog.at_level(logging.INFO):
        res_preserved = client.get("/api/v1/health", headers={"X-Request-ID": safe_id})
    assert res_preserved.headers.get("X-Request-ID") == safe_id

    formatter = StructuredJsonFormatter()
    req_filter = RequestIDFilter()
    matching_records = [r for r in caplog.records if "/api/v1/health" in r.getMessage()]
    assert matching_records
    # Ensure formatter emits JSON with required fields
    record = matching_records[-1]
    req_filter.filter(record)
    parsed = json.loads(formatter.format(record))
    assert {"timestamp", "level", "request_id", "module", "message"} <= set(parsed.keys())

    # 3. Malformed/unsafe header -> replaced with fresh UUID
    unsafe_id = "bad id\r\ninjected=true"
    res_sanitized = client.get("/api/v1/health", headers={"X-Request-ID": unsafe_id})
    sanitized_id = res_sanitized.headers.get("X-Request-ID")
    assert sanitized_id != unsafe_id
    uuid.UUID(sanitized_id)


def test_error_handling_consistency(test_app: FastAPI) -> None:
    """Custom, validation, 404, and 500 errors follow the standardized envelope without traces."""

    @test_app.get("/_test/bad-request")
    async def trigger_bad_request() -> None:
        raise BadRequestException("Invalid filter parameter.")

    @test_app.get("/_test/validate")
    async def trigger_validation(limit: int = Query(..., ge=1)) -> dict[str, int]:
        return {"limit": limit}

    @test_app.get("/_test/unhandled")
    async def trigger_unhandled() -> None:
        raise RuntimeError("Sensitive internal database secret")

    with TestClient(test_app, raise_server_exceptions=False) as test_client:
        res_400 = test_client.get("/_test/bad-request")
        assert res_400.status_code == 400
        assert res_400.json()["success"] is False
        assert res_400.json()["error"]["code"] == "bad_request"
        assert res_400.json()["error"]["request_id"] == res_400.headers["X-Request-ID"]

        res_422 = test_client.get("/_test/validate?limit=not-an-int")
        assert res_422.status_code == 422
        assert res_422.json()["error"]["code"] == "validation_error"
        assert res_422.json()["error"]["field_errors"]

        res_404 = test_client.get("/api/v1/does-not-exist")
        assert res_404.status_code == 404
        assert res_404.json()["error"]["code"] == "not_found"

        res_500 = test_client.get("/_test/unhandled")
        assert res_500.status_code == 500
        assert res_500.json()["error"]["code"] == "internal_server_error"
        assert "Sensitive internal" not in res_500.text
        assert "Traceback" not in res_500.text


def test_missing_environment_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings validation fails safely when required environment variables are missing."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)

    missing_fields = {err["loc"][0] for err in exc_info.value.errors()}
    assert "DATABASE_URL" in missing_fields
    assert "REDIS_URL" in missing_fields

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            DATABASE_URL="invalid-url-without-scheme",
            REDIS_URL="http://not-redis:6379/0",
        )
