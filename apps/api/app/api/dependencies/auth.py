"""Authentication FastAPI dependencies with server-side session verification."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.constants import ACCESS_COOKIE_NAME
from app.core.exceptions import ForbiddenException, UnauthorizedException
from app.db.session import get_db
from app.db.tenant_context import set_tenant_context
from app.models.session import AuthSession
from app.models.user import User
from app.services.token_service import decode_access_token


@dataclass(frozen=True)
class AuthContext:
    user: User
    session: AuthSession


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def get_current_auth(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthContext:
    """Authenticate the caller via HttpOnly access cookie and verify live server-side session."""
    token = request.cookies.get(ACCESS_COOKIE_NAME)
    if not token:
        raise UnauthorizedException("Authentication required.", code="unauthorized")

    payload = decode_access_token(token, settings)
    user_id = uuid.UUID(str(payload["sub"]))
    session_id = uuid.UUID(str(payload["sid"]))

    auth_session = db.execute(
        select(AuthSession).where(
            AuthSession.id == session_id,
            AuthSession.user_id == user_id,
        )
    ).scalar_one_or_none()

    now = datetime.now(UTC)
    if (
        auth_session is None
        or auth_session.revoked_at is not None
        or _ensure_utc(auth_session.expires_at) <= now
    ):
        raise UnauthorizedException(
            "Session is invalid or has been revoked.", code="session_revoked"
        )

    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None or not user.is_active:
        raise UnauthorizedException("Account is inactive or unavailable.", code="account_inactive")

    set_tenant_context(db, user_id=user.id)
    return AuthContext(user=user, session=auth_session)


def get_verified_auth(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
) -> AuthContext:
    """Require an authenticated user with a verified email address."""
    if not auth.user.is_email_verified:
        raise ForbiddenException(
            "Please verify your email address before accessing workspaces.",
            code="email_not_verified",
        )
    return auth


CurrentAuthDep = Annotated[AuthContext, Depends(get_current_auth)]
VerifiedAuthDep = Annotated[AuthContext, Depends(get_verified_auth)]
