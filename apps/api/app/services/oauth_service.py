"""Google and GitHub OAuth 2.0 authentication service."""

import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.constants import PlatformRole
from app.core.exceptions import BadRequestException, ForbiddenException
from app.core.security import (
    generate_opaque_token,
    hash_password,
    hash_token,
    normalize_email,
    sanitize_user_agent,
)
from app.models.oauth_account import OAuthAccount
from app.models.session import AuthSession
from app.models.user import User
from app.services.audit_service import record_audit_event
from app.services.auth_service import IssuedSessionTokens
from app.services.token_service import create_access_token

SUPPORTED_OAUTH_PROVIDERS = frozenset({"google", "github"})


@dataclass(frozen=True)
class OAuthUserProfile:
    provider: str
    provider_account_id: str
    email: str
    full_name: str
    avatar_url: str | None = None


def get_oauth_provider_status(settings: Settings) -> dict[str, dict[str, bool]]:
    """Return which OAuth providers have client credentials configured."""
    return {
        "google": {
            "enabled": bool(settings.google_client_id and settings.google_client_secret),
        },
        "github": {
            "enabled": bool(settings.github_client_id and settings.github_client_secret),
        },
    }


def _callback_url(provider: str, settings: Settings) -> str:
    base = settings.frontend_url.rstrip("/")
    return f"{base}/api/v1/auth/oauth/{provider}/callback"


def build_authorization_url(*, provider: str, state: str, settings: Settings) -> str:
    """Build the provider's OAuth 2.0 authorization redirect URL."""
    redirect_uri = _callback_url(provider, settings)
    if provider == "google":
        if not settings.google_client_id or not settings.google_client_secret:
            raise BadRequestException("Google sign-in is not configured on this server.")
        params = urlencode(
            {
                "client_id": settings.google_client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "openid email profile",
                "state": state,
                "access_type": "online",
                "prompt": "select_account",
            }
        )
        return f"https://accounts.google.com/o/oauth2/v2/auth?{params}"

    if provider == "github":
        if not settings.github_client_id or not settings.github_client_secret:
            raise BadRequestException("GitHub sign-in is not configured on this server.")
        params = urlencode(
            {
                "client_id": settings.github_client_id,
                "redirect_uri": redirect_uri,
                "scope": "read:user user:email",
                "state": state,
            }
        )
        return f"https://github.com/login/oauth/authorize?{params}"

    raise BadRequestException("Unsupported OAuth provider.")


async def exchange_code_for_profile(
    *, provider: str, code: str, settings: Settings
) -> OAuthUserProfile:
    """Exchange OAuth authorization code for a verified external user profile."""
    redirect_uri = _callback_url(provider, settings)

    async with httpx.AsyncClient(timeout=10.0) as client:
        if provider == "google":
            token_res = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            if token_res.status_code != 200:
                raise BadRequestException("Google token exchange failed.")
            access_token = token_res.json().get("access_token")
            if not access_token:
                raise BadRequestException("Google access token missing.")

            userinfo_res = await client.get(
                "https://www.googleapis.com/oauth2/v3/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if userinfo_res.status_code != 200:
                raise BadRequestException("Could not fetch Google user profile.")
            info = userinfo_res.json()
            if not info.get("email") or not info.get("email_verified"):
                raise ForbiddenException("Your Google account must have a verified email address.")
            return OAuthUserProfile(
                provider="google",
                provider_account_id=str(info["sub"]),
                email=str(info["email"]),
                full_name=str(info.get("name") or info["email"].split("@")[0]),
                avatar_url=info.get("picture"),
            )

        if provider == "github":
            token_res = await client.post(
                "https://github.com/login/oauth/access_token",
                headers={"Accept": "application/json"},
                data={
                    "code": code,
                    "client_id": settings.github_client_id,
                    "client_secret": settings.github_client_secret,
                    "redirect_uri": redirect_uri,
                },
            )
            if token_res.status_code != 200:
                raise BadRequestException("GitHub token exchange failed.")
            access_token = token_res.json().get("access_token")
            if not access_token:
                raise BadRequestException("GitHub access token missing.")

            gh_headers = {
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
            }
            user_res = await client.get("https://api.github.com/user", headers=gh_headers)
            if user_res.status_code != 200:
                raise BadRequestException("Could not fetch GitHub user profile.")
            user_info = user_res.json()

            emails_res = await client.get("https://api.github.com/user/emails", headers=gh_headers)
            verified_email = None
            if emails_res.status_code == 200:
                emails = emails_res.json()
                primary_verified = next(
                    (e["email"] for e in emails if e.get("primary") and e.get("verified")),
                    None,
                )
                any_verified = next((e["email"] for e in emails if e.get("verified")), None)
                verified_email = primary_verified or any_verified

            if not verified_email:
                raise ForbiddenException("Your GitHub account must have a verified email address.")

            return OAuthUserProfile(
                provider="github",
                provider_account_id=str(user_info["id"]),
                email=str(verified_email),
                full_name=str(
                    user_info.get("name") or user_info.get("login") or verified_email.split("@")[0]
                ),
                avatar_url=user_info.get("avatar_url"),
            )

    raise BadRequestException("Unsupported OAuth provider.")


def complete_oauth_login(
    db: Session,
    *,
    profile: OAuthUserProfile,
    user_agent: str | None,
    settings: Settings,
) -> IssuedSessionTokens:
    """Link or create user from a verified OAuth profile and issue standard session tokens."""
    now = datetime.now(UTC)
    normalized = normalize_email(profile.email)

    oauth_row = db.execute(
        select(OAuthAccount).where(
            OAuthAccount.provider == profile.provider,
            OAuthAccount.provider_account_id == profile.provider_account_id,
        )
    ).scalar_one_or_none()

    if oauth_row is not None:
        user = db.execute(select(User).where(User.id == oauth_row.user_id)).scalar_one()
        oauth_row.provider_email = normalized
        oauth_row.updated_at = now
    else:
        user = db.execute(
            select(User).where(User.normalized_email == normalized)
        ).scalar_one_or_none()
        if user is None:
            # High-entropy unusable random password hash for OAuth-created accounts
            unusable_secret = f"oauth-{secrets.token_urlsafe(48)}"
            user = User(
                email=profile.email.strip(),
                normalized_email=normalized,
                password_hash=hash_password(unusable_secret),
                full_name=profile.full_name.strip()[:160],
                avatar_url=profile.avatar_url,
                platform_role=PlatformRole.USER.value,
                is_active=True,
                is_email_verified=True,
                email_verified_at=now,
                created_at=now,
                updated_at=now,
            )
            db.add(user)
            db.flush()
        else:
            if not user.is_email_verified:
                user.is_email_verified = True
                user.email_verified_at = now
            if not user.avatar_url and profile.avatar_url:
                user.avatar_url = profile.avatar_url

        db.add(
            OAuthAccount(
                user_id=user.id,
                provider=profile.provider,
                provider_account_id=profile.provider_account_id,
                provider_email=normalized,
                created_at=now,
                updated_at=now,
            )
        )

    if not user.is_active:
        raise ForbiddenException("Account is inactive.", code="account_inactive")

    user.last_login_at = now
    user.updated_at = now

    raw_refresh = generate_opaque_token(48)
    csrf_token = generate_opaque_token(32)
    auth_session = AuthSession(
        user_id=user.id,
        token_family_id=uuid.uuid4(),
        refresh_token_hash=hash_token(raw_refresh),
        user_agent_summary=sanitize_user_agent(user_agent),
        created_at=now,
        last_used_at=now,
        expires_at=now + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(auth_session)
    db.flush()

    access_token = create_access_token(
        user_id=user.id,
        session_id=auth_session.id,
        settings=settings,
    )
    record_audit_event(
        db,
        action="auth.oauth_login_succeeded",
        resource_type="auth_session",
        actor_user_id=user.id,
        resource_id=auth_session.id,
        metadata={"provider": profile.provider},
    )
    db.commit()

    return IssuedSessionTokens(
        user=user,
        session=auth_session,
        access_token=access_token,
        refresh_token=raw_refresh,
        csrf_token=csrf_token,
    )
