"""M02.45 — Security regression tests (CSRF, Origin, mass assignment, JWT, rate limiting)."""

import re
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.constants import ACCESS_COOKIE_NAME, CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from app.db.base import Base
from app.db.session import get_engine
from app.services.email_service import get_email_service

PW = "Security-Regression-Passphrase-2026!"


def _register_verify_login(client: TestClient, settings: Settings, email: str) -> None:
    assert (
        client.post(
            "/api/v1/auth/register",
            json={"full_name": "Sec User", "email": email, "password": PW},
        ).status_code
        == 201
    )
    last = get_email_service(settings).outbox[-1]
    token = re.search(r"token=([A-Za-z0-9_-]+)", last.text_body).group(1)
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    assert (
        client.post("/api/v1/auth/login", json={"email": email, "password": PW}).status_code == 200
    )


def test_role_injection_and_mass_assignment_rejected(
    client: TestClient, test_settings: Settings
) -> None:
    Base.metadata.create_all(bind=get_engine())
    get_email_service(test_settings).outbox.clear()

    # Role injection during public registration must be rejected (422 extra=forbid)
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Attacker",
            "email": "attacker@evil.com",
            "password": PW,
            "platform_role": "super_admin",
            "is_email_verified": True,
        },
    )
    assert res.status_code == 422

    _register_verify_login(client, test_settings, "mass@assign.com")
    csrf = client.cookies.get(CSRF_COOKIE_NAME)

    # Mass assignment on profile update rejected
    patch_res = client.patch(
        "/api/v1/users/me",
        json={"full_name": "Legit", "platform_role": "super_admin", "is_email_verified": False},
        headers={CSRF_HEADER_NAME: csrf},
    )
    assert patch_res.status_code == 422


def test_csrf_and_origin_enforcement(client: TestClient, test_settings: Settings) -> None:
    Base.metadata.create_all(bind=get_engine())
    get_email_service(test_settings).outbox.clear()
    _register_verify_login(client, test_settings, "csrf@test.com")

    # Missing CSRF header on state-changing cookie-authenticated request -> 403
    no_csrf = client.post(
        "/api/v1/organizations",
        json={
            "name": "No CSRF Org",
            "country_code": "US",
            "timezone": "UTC",
            "default_currency": "USD",
        },
    )
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "csrf_validation_failed"

    # Mismatched CSRF header -> 403
    bad_csrf = client.post(
        "/api/v1/organizations",
        json={
            "name": "Bad CSRF Org",
            "country_code": "US",
            "timezone": "UTC",
            "default_currency": "USD",
        },
        headers={CSRF_HEADER_NAME: "wrong-csrf-token"},
    )
    assert bad_csrf.status_code == 403

    # Untrusted Origin header -> 403
    csrf = client.cookies.get(CSRF_COOKIE_NAME)
    bad_origin = client.post(
        "/api/v1/organizations",
        json={
            "name": "Evil Origin Org",
            "country_code": "US",
            "timezone": "UTC",
            "default_currency": "USD",
        },
        headers={CSRF_HEADER_NAME: csrf, "Origin": "https://evil.example.net"},
    )
    assert bad_origin.status_code == 403

    # Valid Origin + valid CSRF succeeds and returns security headers
    ok = client.post(
        "/api/v1/organizations",
        json={
            "name": "Valid Org",
            "country_code": "US",
            "timezone": "UTC",
            "default_currency": "USD",
        },
        headers={CSRF_HEADER_NAME: csrf, "Origin": "http://localhost:3000"},
    )
    assert ok.status_code == 201
    assert ok.headers["X-Content-Type-Options"] == "nosniff"
    assert ok.headers["X-Frame-Options"] == "DENY"
    assert ok.headers["Cache-Control"] == "no-store"


def test_tampered_jwt_and_rate_limit_429(
    client: TestClient, test_settings: Settings, monkeypatch
) -> None:
    Base.metadata.create_all(bind=get_engine())

    # Tampered / unsigned JWT rejected
    client.cookies.set(ACCESS_COOKIE_NAME, "eyJhbGciOiJub25lIn0.eyJzdWIiOiIxMjMifQ.", path="/")
    assert client.get("/api/v1/auth/me").status_code == 401
    client.cookies.clear()

    # Simulated Redis rate limit hit returns HTTP 429 + Retry-After
    from app.core.config import get_settings

    monkeypatch.setenv("AUTH_RATE_LIMIT_ENABLED", "true")
    get_settings.cache_clear()

    mock_redis = MagicMock()
    mock_redis.incr.return_value = 999
    mock_redis.ttl.return_value = 120
    with patch("app.services.rate_limit_service.redis.Redis.from_url", return_value=mock_redis):
        res = client.post(
            "/api/v1/auth/login",
            json={"email": "anyone@example.com", "password": PW},
        )
    assert res.status_code == 429
    assert res.headers.get("Retry-After") == "120"
