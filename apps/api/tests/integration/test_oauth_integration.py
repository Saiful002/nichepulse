"""Integration tests for Google and GitHub OAuth 2.0 login, state validation, and linking."""

from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.constants import ACCESS_COOKIE_NAME, CSRF_COOKIE_NAME
from app.db.base import Base
from app.db.session import get_engine
from app.services.oauth_service import OAuthUserProfile


def test_oauth_providers_status_and_unconfigured_redirect(client: TestClient, monkeypatch) -> None:
    """Reports provider availability and safely redirects if OAuth credentials are unset."""
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "")
    monkeypatch.setenv("GITHUB_CLIENT_ID", "")
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "")
    get_settings.cache_clear()

    res = client.get("/api/v1/auth/oauth/providers")
    assert res.status_code == 200
    assert res.json()["providers"]["google"]["enabled"] is False
    assert res.json()["providers"]["github"]["enabled"] is False

    redirect = client.get("/api/v1/auth/oauth/google/login", follow_redirects=False)
    assert redirect.status_code == 302
    assert "oauth_error=google_not_configured" in redirect.headers["location"]


def test_google_and_github_oauth_login_flow_and_state_protection(
    client: TestClient, test_settings: Settings, monkeypatch
) -> None:
    """Verifies state validation, new OAuth user creation, cookie issuance, and account linking."""
    Base.metadata.create_all(bind=get_engine())
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-google-client")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-google-secret")
    monkeypatch.setenv("GITHUB_CLIENT_ID", "test-github-client")
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "test-github-secret")
    get_settings.cache_clear()

    # 1. Start Google login -> sets HttpOnly state cookie and redirects to Google
    start = client.get("/api/v1/auth/oauth/google/login", follow_redirects=False)
    assert start.status_code == 302
    location = start.headers["location"]
    assert location.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    state = parse_qs(urlparse(location).query)["state"][0]

    # 2. Invalid state rejected
    bad_cb = client.get(
        "/api/v1/auth/oauth/google/callback?code=abc&state=tampered-state",
        follow_redirects=False,
    )
    assert bad_cb.status_code == 302
    assert "oauth_error=invalid_state" in bad_cb.headers["location"]

    # 3. Valid Google callback creates verified user, sets HttpOnly cookies, redirects to onboarding
    mock_google_profile = OAuthUserProfile(
        provider="google",
        provider_account_id="google-sub-12345",
        email="founder@skincare.com",
        full_name="Founder Google",
        avatar_url="https://example.com/g.png",
    )
    with patch(
        "app.services.oauth_service.exchange_code_for_profile",
        new=AsyncMock(return_value=mock_google_profile),
    ):
        cb = client.get(
            f"/api/v1/auth/oauth/google/callback?code=valid-code&state={state}",
            follow_redirects=False,
        )
    assert cb.status_code == 302
    assert cb.headers["location"].endswith("/onboarding/create-workspace")
    assert ACCESS_COOKIE_NAME in client.cookies
    assert CSRF_COOKIE_NAME in client.cookies

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "founder@skincare.com"
    assert me.json()["user"]["is_email_verified"] is True

    # 4. Subsequent GitHub login with same verified email links to the same user account
    client.cookies.clear()
    gh_start = client.get("/api/v1/auth/oauth/github/login", follow_redirects=False)
    assert gh_start.status_code == 302
    gh_state = parse_qs(urlparse(gh_start.headers["location"]).query)["state"][0]

    mock_github_profile = OAuthUserProfile(
        provider="github",
        provider_account_id="gh-987654",
        email="founder@skincare.com",
        full_name="Founder GitHub",
        avatar_url="https://example.com/gh.png",
    )
    with patch(
        "app.services.oauth_service.exchange_code_for_profile",
        new=AsyncMock(return_value=mock_github_profile),
    ):
        gh_cb = client.get(
            f"/api/v1/auth/oauth/github/callback?code=gh-code&state={gh_state}",
            follow_redirects=False,
        )
    assert gh_cb.status_code == 302
    me_after = client.get("/api/v1/auth/me")
    assert me_after.status_code == 200
    assert me_after.json()["user"]["id"] == me.json()["user"]["id"]
