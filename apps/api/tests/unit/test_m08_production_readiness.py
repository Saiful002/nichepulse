"""Milestone 08 Production Readiness, Vercel Serverless, Storage, Budget & Security Tests."""

from __future__ import annotations

import uuid
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.core.logging import redact_secrets
from app.db.base import Base
from app.db.session import _build_engine, get_engine, get_session_factory
from app.models.competitor_discovery import AIUsageLog
from app.services.gemini_service import GeminiService, GeminiServiceError
from app.services.job_dispatcher_service import dispatch_job
from app.services.report_storage_service import VercelBlobReportStorage


def _base_settings_kwargs(**overrides) -> dict:
    base = {
        "_env_file": None,
        "APP_NAME": "SignalIntel",
        "APP_ENV": "test",
        "DATABASE_URL": "sqlite:///./m08_unit.db",
        "REDIS_URL": "redis://127.0.0.1:6399/0",
    }
    base.update(overrides)
    return base


def test_m08_vercel_asgi_entrypoint_serves_health(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./m08_asgi.db")
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6399/0")
    from api.index import app as vercel_app

    with TestClient(vercel_app) as c:
        res = c.get("/api/v1/health")
        assert res.status_code == 200
        assert res.json()["status"] in ("ok", "healthy")


def test_m08_production_validators_block_insecure_config() -> None:
    # Placeholder JWT blocked in production
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(**_base_settings_kwargs(APP_ENV="production", AUTH_COOKIE_SECURE=True))

    # Local storage blocked on Vercel production
    with pytest.raises(ValidationError, match="OBJECT_STORAGE_PROVIDER"):
        Settings(
            **_base_settings_kwargs(
                APP_ENV="production",
                JWT_SECRET_KEY="a" * 40,
                AUTH_COOKIE_SECURE=True,
                VERCEL=True,
                OBJECT_STORAGE_PROVIDER="local",
            )
        )

    # Valid Vercel production configuration passes
    prod = Settings(
        **_base_settings_kwargs(
            APP_ENV="production",
            JWT_SECRET_KEY="s" * 48,
            AUTH_COOKIE_SECURE=True,
            VERCEL=True,
            OBJECT_STORAGE_PROVIDER="vercel_blob",
            BLOB_READ_WRITE_TOKEN="vercel_blob_rw_test_token",
            ALLOWED_ORIGINS="https://www.signalintel.com",
            BILLING_ENABLED=False,
        )
    )
    assert prod.is_production is True
    assert prod.effective_blob_token == "vercel_blob_rw_test_token"


def test_m08_serverless_null_pool_engine() -> None:
    settings = Settings(
        **_base_settings_kwargs(
            DATABASE_URL="postgresql+psycopg://user:pass@ep-demo.us-east-1.aws.neon.tech/neondb?sslmode=require",
            DB_USE_NULL_POOL=True,
        )
    )
    engine = _build_engine(settings)
    try:
        assert isinstance(engine.pool, NullPool)
    finally:
        engine.dispose()


def test_m08_vercel_blob_storage_roundtrip_and_guards() -> None:
    store: dict[str, bytes] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PUT":
            url = f"https://demo.public.blob.vercel-storage.com{request.url.path}"
            store[url] = request.content
            return httpx.Response(200, json={"url": url})
        if request.method == "GET":
            data = store.get(str(request.url))
            return httpx.Response(200, content=data) if data is not None else httpx.Response(404)
        if request.method == "HEAD":
            return httpx.Response(200 if str(request.url) in store else 404)
        if request.method == "POST" and request.url.path.endswith("/delete"):
            store.clear()
            return httpx.Response(200, json={"deleted": True})
        return httpx.Response(404)

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    backend = VercelBlobReportStorage(
        token="vercel_blob_rw_unit_test",
        max_bytes=1024,
        http_client=mock_client,
    )
    org_id = uuid.uuid4()
    rep_id = uuid.uuid4()

    blob_url = backend.save_bytes(
        organization_id=org_id, report_id=rep_id, version=1, ext="pdf", data=b"%PDF-1.4 test"
    )
    assert blob_url.startswith("https://")
    assert backend.exists(blob_url) is True
    assert backend.read_bytes(blob_url) == b"%PDF-1.4 test"
    assert backend.delete(blob_url) is True

    with pytest.raises(ValueError, match="Unsupported"):
        backend.save_bytes(
            organization_id=org_id, report_id=rep_id, version=1, ext="exe", data=b"bad"
        )
    with pytest.raises(ValueError, match="maximum allowed size"):
        backend.save_bytes(
            organization_id=org_id, report_id=rep_id, version=1, ext="pdf", data=b"x" * 2048
        )


def test_m08_gemini_cost_estimation_and_budget_guardrails(client: TestClient) -> None:
    Base.metadata.create_all(bind=get_engine())
    settings = Settings(
        **_base_settings_kwargs(
            GEMINI_INPUT_PRICE_PER_1M_USD=0.10,
            GEMINI_OUTPUT_PRICE_PER_1M_USD=0.40,
            GEMINI_DAILY_BUDGET_USD=1.00,
            GEMINI_ORG_DAILY_BUDGET_USD=0.50,
        )
    )
    svc = GeminiService(settings)
    cost = svc.estimate_cost_usd(1_000_000, 500_000)
    assert cost == Decimal("0.300000")

    db = get_session_factory()()
    try:
        org_id = uuid.uuid4()
        db.add(
            AIUsageLog(
                organization_id=org_id,
                ai_operation="test_op",
                model_name="gemini-3.5-flash-lite",
                input_tokens=1000,
                output_tokens=500,
                search_grounding_used=False,
                request_duration_ms=120,
                request_status="succeeded",
                retry_count=0,
                estimated_cost_usd=Decimal("0.600000"),
            )
        )
        db.commit()
        with pytest.raises(GeminiServiceError) as exc_info:
            svc.check_budget_guardrails(db, organization_id=org_id)
        assert exc_info.value.code == "gemini_org_budget_exceeded"
        assert exc_info.value.retryable is False
    finally:
        db.close()


def test_m08_log_secret_redaction() -> None:
    msg = (
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abc "
        "gemini=AIzaSyDummySecretKey1234567890abcdef "
        "paddle=pdl_sdbx_apikey_0123456789abcdef "
        "stripe=sk_test_1234567890abcdef"
    )
    cleaned = redact_secrets(msg)
    assert "eyJhbGci" not in cleaned
    assert "AIzaSyDummy" not in cleaned
    assert "pdl_sdbx_apikey_" not in cleaned
    assert "sk_test_123456" not in cleaned
    assert "[REDACTED]" in cleaned


def test_m08_internal_schedule_and_job_endpoints_require_secret(
    client: TestClient, monkeypatch
) -> None:
    # Unconfigured secret -> 403
    monkeypatch.setenv("INTERNAL_JOB_SECRET", "")
    monkeypatch.setenv("SCHEDULE_SECRET", "")
    monkeypatch.setenv("CRON_SECRET", "")
    from app.core.config import get_settings

    get_settings.cache_clear()
    res_no_cfg = client.get("/api/v1/internal/schedules/tick")
    assert res_no_cfg.status_code == 403

    # Configured secret -> invalid header rejected (401), valid Bearer accepted (200)
    monkeypatch.setenv("CRON_SECRET", "super-secret-cron-token-2027")
    get_settings.cache_clear()

    assert (
        client.get(
            "/api/v1/internal/schedules/tick",
            headers={"Authorization": "Bearer wrong-token"},
        ).status_code
        == 401
    )

    ok_tick = client.get(
        "/api/v1/internal/schedules/tick?scope=all",
        headers={"Authorization": "Bearer super-secret-cron-token-2027"},
    )
    assert ok_tick.status_code == 200
    tasks = ok_tick.json()["schedule_tick"]["tasks"]
    assert tasks["newslm_15m_collection"]["coverage"] == ["Bangladesh", "International"]
    assert tasks["newslm_15m_collection"]["interval_minutes"] == 15

    ok_job = client.post(
        "/api/v1/internal/jobs/execute",
        json={
            "job_type": "report",
            "job_id": str(uuid.uuid4()),
            "organization_id": str(uuid.uuid4()),
        },
        headers={"X-Internal-Job-Secret": "super-secret-cron-token-2027"},
    )
    assert ok_job.status_code == 200
    assert ok_job.json()["execution"]["status"] == "accepted"

    ok_ready = client.get(
        "/api/v1/internal/ops/readiness",
        headers={"X-Internal-Job-Secret": "super-secret-cron-token-2027"},
    )
    assert ok_ready.status_code == 200
    assert ok_ready.json()["readiness"]["app_name"] == "SignalIntel"


def test_m08_qstash_dispatcher() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        return httpx.Response(201, json={"messageId": "msg_qstash_001"})

    settings = Settings(
        **_base_settings_kwargs(
            JOB_DISPATCH_MODE="qstash",
            QSTASH_TOKEN="qstash_test_token",
            BACKEND_URL="https://api.signalintel.com",
            INTERNAL_JOB_SECRET="int_secret_123",
        )
    )
    res = dispatch_job(
        settings,
        job_type="collection",
        job_id=uuid.uuid4(),
        organization_id=uuid.uuid4(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert res.dispatched is True
    assert res.reference_id == "msg_qstash_001"
    assert captured["url"].endswith("/https://api.signalintel.com/api/v1/internal/jobs/execute")
    assert captured["headers"]["upstash-forward-x-internal-job-secret"] == "int_secret_123"
