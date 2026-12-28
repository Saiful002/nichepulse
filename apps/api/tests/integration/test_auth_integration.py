"""M02.42 — Authentication, verification, refresh rotation, session, and password recovery tests."""

import re
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.constants import ACCESS_COOKIE_NAME, CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from app.core.security import hash_token
from app.db.base import Base
from app.db.session import get_engine, get_session_factory
from app.models.user import User
from app.models.verification_token import EmailVerificationToken
from app.services.email_service import get_email_service

STRONG_PW_1 = "Barrier-Serum-Passphrase-2026!"
STRONG_PW_2 = "Ceramide-Night-Cream-2026-New!"


def _init_db() -> None:
    Base.metadata.create_all(bind=get_engine())


def _csrf_headers(client: TestClient) -> dict[str, str]:
    csrf = client.cookies.get(CSRF_COOKIE_NAME)
    return {CSRF_HEADER_NAME: csrf} if csrf else {}


def _extract_token_from_last_email(settings: Settings) -> str:
    outbox = get_email_service(settings).outbox
    assert outbox, "Expected an email in test outbox"
    last = outbox[-1]
    match = re.search(r"token=([A-Za-z0-9_-]+)", last.text_body)
    assert match, f"No token link found in email: {last.text_body}"
    return match.group(1)


def _register_and_verify(
    client: TestClient, settings: Settings, *, email: str, full_name: str, password: str
) -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={"full_name": full_name, "email": email, "password": password},
    )
    assert res.status_code == 201
    token = _extract_token_from_last_email(settings)
    verify_res = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert verify_res.status_code == 200


def test_full_auth_lifecycle_and_refresh_replay_protection(
    client: TestClient, test_settings: Settings
) -> None:
    _init_db()
    get_email_service(test_settings).outbox.clear()

    # 1. Invalid registration (weak password)
    weak_res = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Alex", "email": "alex@glow.com", "password": "short"},
    )
    assert weak_res.status_code == 400

    # 2. Successful registration + unverified login blocked
    reg = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Alex Morgan", "email": "Alex@Glow.com", "password": STRONG_PW_1},
    )
    assert reg.status_code == 201
    verify_token = _extract_token_from_last_email(test_settings)

    unverified_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alex@glow.com", "password": STRONG_PW_1},
    )
    assert unverified_login.status_code == 403
    assert unverified_login.json()["error"]["code"] == "email_not_verified"

    # 3. Duplicate registration returns generic 201 without leaking existence
    dup = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Other", "email": "alex@glow.com", "password": STRONG_PW_1},
    )
    assert dup.status_code == 201
    # Duplicate resent a new verification token, revoking the old one!
    new_verify_token = _extract_token_from_last_email(test_settings)
    assert client.post("/api/v1/auth/verify-email", json={"token": verify_token}).status_code == 400

    # 4. Verify email succeeds once and cannot be reused
    assert (
        client.post("/api/v1/auth/verify-email", json={"token": new_verify_token}).status_code
        == 200
    )
    assert (
        client.post("/api/v1/auth/verify-email", json={"token": new_verify_token}).status_code
        == 400
    )

    # 5. Wrong password fails with generic 401
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alex@glow.com", "password": "Wrong-Password-Long-Enough-99!"},
    )
    assert bad_login.status_code == 401

    # 6. Successful login sets HttpOnly cookies and returns safe profile
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "alex@glow.com", "password": STRONG_PW_1},
    )
    assert login_res.status_code == 200
    assert "password_hash" not in login_res.text
    assert ACCESS_COOKIE_NAME in client.cookies
    assert CSRF_COOKIE_NAME in client.cookies

    # 7. GET /auth/me & PATCH /users/me
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"].lower() == "alex@glow.com"

    patch_profile = client.patch(
        "/api/v1/users/me",
        json={"full_name": "Alex M. Founder"},
        headers=_csrf_headers(client),
    )
    assert patch_profile.status_code == 200
    assert patch_profile.json()["user"]["full_name"] == "Alex M. Founder"

    # 8. Refresh token rotation + replay detection
    old_refresh = client.cookies.get("np_refresh_token")
    assert old_refresh is not None

    refreshed = client.post("/api/v1/auth/refresh", headers=_csrf_headers(client))
    assert refreshed.status_code == 200
    new_refresh = client.cookies.get("np_refresh_token")
    assert new_refresh != old_refresh

    # Replaying the rotated old refresh token revokes the entire token family!
    client.cookies.set("np_refresh_token", old_refresh, path="/api/v1/auth")
    replay = client.post("/api/v1/auth/refresh", headers=_csrf_headers(client))
    assert replay.status_code == 401

    # Even the newer token in that family is now revoked
    client.cookies.set("np_refresh_token", new_refresh, path="/api/v1/auth")
    after_replay = client.post("/api/v1/auth/refresh", headers=_csrf_headers(client))
    assert after_replay.status_code == 401


def test_logout_sessions_and_password_recovery(client: TestClient, test_settings: Settings) -> None:
    _init_db()
    get_email_service(test_settings).outbox.clear()

    _register_and_verify(
        client,
        test_settings,
        email="sara@beauty.com",
        full_name="Sara Chen",
        password=STRONG_PW_1,
    )

    # Sign in and inspect sessions
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "sara@beauty.com", "password": STRONG_PW_1},
        ).status_code
        == 200
    )
    sessions_res = client.get("/api/v1/auth/sessions")
    assert sessions_res.status_code == 200
    assert len(sessions_res.json()["sessions"]) == 1
    assert sessions_res.json()["sessions"][0]["is_current"] is True

    # Logout revokes current session
    old_access = client.cookies.get(ACCESS_COOKIE_NAME)
    logout_res = client.post("/api/v1/auth/logout", headers=_csrf_headers(client))
    assert logout_res.status_code == 200

    # Reusing revoked access cookie is rejected by server-side session check
    client.cookies.set(ACCESS_COOKIE_NAME, old_access, path="/")
    assert client.get("/api/v1/auth/me").status_code == 401
    client.cookies.clear()

    # Forgot password (non-enumerating for unknown & known)
    assert (
        client.post(
            "/api/v1/auth/forgot-password", json={"email": "nobody@unknown.com"}
        ).status_code
        == 200
    )
    assert (
        client.post("/api/v1/auth/forgot-password", json={"email": "sara@beauty.com"}).status_code
        == 200
    )
    reset_token = _extract_token_from_last_email(test_settings)

    # Reset password succeeds once and cannot be reused
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": STRONG_PW_2},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": STRONG_PW_2},
        ).status_code
        == 400
    )

    # Old password fails, new password works
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "sara@beauty.com", "password": STRONG_PW_1},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "sara@beauty.com", "password": STRONG_PW_2},
        ).status_code
        == 200
    )

    # Change password revokes active session
    change_res = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": STRONG_PW_2, "new_password": STRONG_PW_1},
        headers=_csrf_headers(client),
    )
    assert change_res.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401


def test_expired_tokens_and_inactive_account(client: TestClient, test_settings: Settings) -> None:
    _init_db()
    get_email_service(test_settings).outbox.clear()

    reg = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Expired User", "email": "exp@glow.com", "password": STRONG_PW_1},
    )
    assert reg.status_code == 201
    raw_token = _extract_token_from_last_email(test_settings)

    # Expire verification token in DB directly
    db: Session = get_session_factory()()
    try:
        row = db.execute(
            select(EmailVerificationToken).where(
                EmailVerificationToken.token_hash == hash_token(raw_token)
            )
        ).scalar_one()
        row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    finally:
        db.close()

    assert client.post("/api/v1/auth/verify-email", json={"token": raw_token}).status_code == 400

    # Resend, verify, then deactivate user -> login must fail with 403
    assert (
        client.post("/api/v1/auth/resend-verification", json={"email": "exp@glow.com"}).status_code
        == 200
    )
    fresh_token = _extract_token_from_last_email(test_settings)
    assert client.post("/api/v1/auth/verify-email", json={"token": fresh_token}).status_code == 200

    db = get_session_factory()()
    try:
        user = db.execute(select(User).where(User.normalized_email == "exp@glow.com")).scalar_one()
        user.is_active = False
        db.commit()
    finally:
        db.close()

    inactive_login = client.post(
        "/api/v1/auth/login",
        json={"email": "exp@glow.com", "password": STRONG_PW_1},
    )
    assert inactive_login.status_code == 403
