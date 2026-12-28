"""Authentication, session rotation, verification, and password recovery service."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.constants import PlatformRole
from app.core.exceptions import (
    BadRequestException,
    ForbiddenException,
    NotFoundException,
    UnauthorizedException,
)
from app.core.security import (
    generate_opaque_token,
    hash_password,
    hash_token,
    normalize_email,
    password_needs_rehash,
    sanitize_user_agent,
    validate_password_policy,
    verify_dummy_password,
    verify_password,
)
from app.models.password_reset_token import PasswordResetToken
from app.models.session import AuthSession
from app.models.user import User
from app.models.verification_token import EmailVerificationToken
from app.services.audit_service import record_audit_event
from app.services.email_service import get_email_service
from app.services.token_service import create_access_token


@dataclass(frozen=True)
class IssuedSessionTokens:
    user: User
    session: AuthSession
    access_token: str
    refresh_token: str
    csrf_token: str


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _is_postgresql(db: Session) -> bool:
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "postgresql"


def register_user(
    db: Session,
    *,
    full_name: str,
    email: str,
    password: str,
    settings: Settings,
) -> tuple[User | None, str | None]:
    """Register a regular platform user and dispatch a single-use email verification token."""
    normalized = normalize_email(email)
    validate_password_policy(password, email=normalized)

    existing = db.execute(
        select(User).where(User.normalized_email == normalized)
    ).scalar_one_or_none()
    if existing is not None:
        # Avoid disclosing account existence; silently resend only if still unverified
        if not existing.is_email_verified and existing.is_active:
            _issue_verification_token(db, user=existing, settings=settings)
            db.commit()
        return None, None

    now = datetime.now(UTC)
    user = User(
        email=email.strip(),
        normalized_email=normalized,
        password_hash=hash_password(password),
        full_name=full_name.strip(),
        platform_role=PlatformRole.USER.value,
        is_active=True,
        is_email_verified=False,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.flush()

    raw_token = _issue_verification_token(db, user=user, settings=settings)
    record_audit_event(
        db,
        action="user.registered",
        resource_type="user",
        actor_user_id=user.id,
        resource_id=user.id,
    )
    db.commit()
    return user, raw_token


def _issue_verification_token(db: Session, *, user: User, settings: Settings) -> str:
    now = datetime.now(UTC)
    db.execute(
        update(EmailVerificationToken)
        .where(
            EmailVerificationToken.user_id == user.id,
            EmailVerificationToken.consumed_at.is_(None),
            EmailVerificationToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    raw_token = generate_opaque_token(32)
    token_row = EmailVerificationToken(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        created_at=now,
        expires_at=now + timedelta(hours=settings.email_verification_expire_hours),
    )
    db.add(token_row)
    db.flush()

    email_service = get_email_service(settings)
    email_service.send_verification_email(
        to_email=user.email,
        full_name=user.full_name,
        token=raw_token,
    )
    return raw_token


def verify_email_token(db: Session, *, raw_token: str) -> User:
    """Atomically consume a valid email verification token and verify the user."""
    now = datetime.now(UTC)
    token_digest = hash_token(raw_token)
    stmt = select(EmailVerificationToken).where(EmailVerificationToken.token_hash == token_digest)
    if _is_postgresql(db):
        stmt = stmt.with_for_update()

    token_row = db.execute(stmt).scalar_one_or_none()
    if (
        token_row is None
        or token_row.consumed_at is not None
        or token_row.revoked_at is not None
        or _ensure_utc(token_row.expires_at) <= now
    ):
        raise BadRequestException("Verification link is invalid or has expired.")

    user = db.execute(select(User).where(User.id == token_row.user_id)).scalar_one_or_none()
    if user is None or not user.is_active:
        raise BadRequestException("Verification link is invalid or has expired.")

    token_row.consumed_at = now
    user.is_email_verified = True
    user.email_verified_at = now
    user.updated_at = now

    record_audit_event(
        db,
        action="user.email_verified",
        resource_type="user",
        actor_user_id=user.id,
        resource_id=user.id,
    )
    db.commit()
    return user


def resend_verification_email(db: Session, *, email: str, settings: Settings) -> None:
    """Re-issue a verification email for unverified active accounts (non-enumerating)."""
    normalized = normalize_email(email)
    user = db.execute(select(User).where(User.normalized_email == normalized)).scalar_one_or_none()
    if user is None or not user.is_active or user.is_email_verified:
        return
    _issue_verification_token(db, user=user, settings=settings)
    db.commit()


def login_user(
    db: Session,
    *,
    email: str,
    password: str,
    user_agent: str | None,
    settings: Settings,
) -> IssuedSessionTokens:
    """Authenticate a verified active user and create a tracked server-side session."""
    normalized = normalize_email(email)
    user = db.execute(select(User).where(User.normalized_email == normalized)).scalar_one_or_none()

    if user is None:
        verify_dummy_password(password)
        record_audit_event(
            db,
            action="auth.login_failed",
            resource_type="auth_session",
            metadata={"reason": "invalid_credentials"},
        )
        db.commit()
        raise UnauthorizedException("Invalid email or password.", code="invalid_credentials")

    if not verify_password(password, user.password_hash):
        record_audit_event(
            db,
            action="auth.login_failed",
            resource_type="auth_session",
            actor_user_id=user.id,
            metadata={"reason": "invalid_credentials"},
        )
        db.commit()
        raise UnauthorizedException("Invalid email or password.", code="invalid_credentials")

    if not user.is_active:
        record_audit_event(
            db,
            action="auth.login_failed",
            resource_type="auth_session",
            actor_user_id=user.id,
            metadata={"reason": "account_inactive"},
        )
        db.commit()
        raise ForbiddenException("Account is inactive.", code="account_inactive")

    if not user.is_email_verified:
        record_audit_event(
            db,
            action="auth.login_failed",
            resource_type="auth_session",
            actor_user_id=user.id,
            metadata={"reason": "email_not_verified"},
        )
        db.commit()
        raise ForbiddenException(
            "Please verify your email address before signing in.",
            code="email_not_verified",
        )

    now = datetime.now(UTC)
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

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
        action="auth.login_succeeded",
        resource_type="auth_session",
        actor_user_id=user.id,
        resource_id=auth_session.id,
    )
    db.commit()

    return IssuedSessionTokens(
        user=user,
        session=auth_session,
        access_token=access_token,
        refresh_token=raw_refresh,
        csrf_token=csrf_token,
    )


def refresh_session(
    db: Session,
    *,
    raw_refresh_token: str | None,
    user_agent: str | None,
    settings: Settings,
) -> IssuedSessionTokens:
    """Atomically rotate a refresh token and revoke the token family on replay."""
    if not raw_refresh_token:
        raise UnauthorizedException("Refresh token is missing.", code="invalid_refresh_token")

    now = datetime.now(UTC)
    token_digest = hash_token(raw_refresh_token)
    stmt = select(AuthSession).where(AuthSession.refresh_token_hash == token_digest)
    if _is_postgresql(db):
        stmt = stmt.with_for_update()

    existing = db.execute(stmt).scalar_one_or_none()
    if existing is None:
        raise UnauthorizedException("Refresh token is invalid.", code="invalid_refresh_token")

    if existing.revoked_at is not None:
        if existing.revocation_reason == "rotated":
            # Replay of an already-rotated token -> revoke entire family
            db.execute(
                update(AuthSession)
                .where(
                    AuthSession.token_family_id == existing.token_family_id,
                    AuthSession.revoked_at.is_(None),
                )
                .values(
                    revoked_at=now,
                    revocation_reason="refresh_token_replay_detected",
                )
            )
            record_audit_event(
                db,
                action="auth.refresh_replay_detected",
                resource_type="auth_session",
                actor_user_id=existing.user_id,
                resource_id=existing.token_family_id,
            )
            db.commit()
        raise UnauthorizedException(
            "Session has been revoked. Please sign in again.",
            code="refresh_token_reused",
        )

    if _ensure_utc(existing.expires_at) <= now:
        existing.revoked_at = now
        existing.revocation_reason = "expired"
        db.commit()
        raise UnauthorizedException("Refresh token has expired.", code="refresh_token_expired")

    user = db.execute(select(User).where(User.id == existing.user_id)).scalar_one_or_none()
    if user is None or not user.is_active:
        existing.revoked_at = now
        existing.revocation_reason = "account_inactive"
        db.commit()
        raise UnauthorizedException("Account is inactive.", code="account_inactive")

    # Respect absolute session lifetime across the token family
    family_start = db.execute(
        select(AuthSession.created_at)
        .where(AuthSession.token_family_id == existing.token_family_id)
        .order_by(AuthSession.created_at.asc())
        .limit(1)
    ).scalar_one()
    absolute_deadline = _ensure_utc(family_start) + timedelta(
        days=settings.session_absolute_expire_days
    )
    if now >= absolute_deadline:
        existing.revoked_at = now
        existing.revocation_reason = "absolute_session_expired"
        db.commit()
        raise UnauthorizedException("Session lifetime expired.", code="session_expired")

    new_expiry = min(
        now + timedelta(days=settings.refresh_token_expire_days),
        absolute_deadline,
    )

    existing.revoked_at = now
    existing.revocation_reason = "rotated"
    existing.last_used_at = now

    new_raw_refresh = generate_opaque_token(48)
    new_csrf = generate_opaque_token(32)
    new_session = AuthSession(
        user_id=user.id,
        token_family_id=existing.token_family_id,
        refresh_token_hash=hash_token(new_raw_refresh),
        parent_session_id=existing.id,
        user_agent_summary=sanitize_user_agent(user_agent) or existing.user_agent_summary,
        created_at=now,
        last_used_at=now,
        expires_at=new_expiry,
    )
    db.add(new_session)
    db.flush()

    access_token = create_access_token(
        user_id=user.id,
        session_id=new_session.id,
        settings=settings,
    )
    db.commit()

    return IssuedSessionTokens(
        user=user,
        session=new_session,
        access_token=access_token,
        refresh_token=new_raw_refresh,
        csrf_token=new_csrf,
    )


def logout_session(db: Session, *, session: AuthSession) -> None:
    """Revoke the current authentication session."""
    now = datetime.now(UTC)
    if session.revoked_at is None:
        session.revoked_at = now
        session.revocation_reason = "user_logout"
        record_audit_event(
            db,
            action="auth.session_revoked",
            resource_type="auth_session",
            actor_user_id=session.user_id,
            resource_id=session.id,
            metadata={"reason": "user_logout"},
        )
        db.commit()


def logout_all_sessions(db: Session, *, user_id: uuid.UUID) -> int:
    """Revoke all active sessions belonging to the user."""
    now = datetime.now(UTC)
    result = db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now, revocation_reason="user_logout_all")
    )
    record_audit_event(
        db,
        action="auth.session_revoked",
        resource_type="auth_session",
        actor_user_id=user_id,
        metadata={"reason": "user_logout_all"},
    )
    db.commit()
    return result.rowcount or 0


def list_active_sessions(db: Session, *, user_id: uuid.UUID) -> list[AuthSession]:
    """List active, unexpired sessions for the authenticated user only."""
    now = datetime.now(UTC)
    rows = db.execute(
        select(AuthSession)
        .where(
            AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now,
        )
        .order_by(AuthSession.last_used_at.desc())
    ).scalars()
    return list(rows)


def revoke_specific_session(db: Session, *, user_id: uuid.UUID, session_id: uuid.UUID) -> None:
    """Revoke a single session owned by the authenticated user."""
    target = db.execute(
        select(AuthSession).where(
            AuthSession.id == session_id,
            AuthSession.user_id == user_id,
        )
    ).scalar_one_or_none()
    if target is None:
        raise NotFoundException("Session not found.")

    if target.revoked_at is None:
        target.revoked_at = datetime.now(UTC)
        target.revocation_reason = "user_revoked_session"
        record_audit_event(
            db,
            action="auth.session_revoked",
            resource_type="auth_session",
            actor_user_id=user_id,
            resource_id=target.id,
            metadata={"reason": "user_revoked_session"},
        )
        db.commit()


def request_password_reset(db: Session, *, email: str, settings: Settings) -> None:
    """Issue a short-lived hashed password reset token for eligible accounts (non-enumerating)."""
    normalized = normalize_email(email)
    user = db.execute(select(User).where(User.normalized_email == normalized)).scalar_one_or_none()
    if user is None or not user.is_active:
        return

    now = datetime.now(UTC)
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.consumed_at.is_(None),
            PasswordResetToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    raw_token = generate_opaque_token(32)
    reset_row = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        created_at=now,
        expires_at=now + timedelta(minutes=settings.password_reset_expire_minutes),
    )
    db.add(reset_row)
    db.flush()

    get_email_service(settings).send_password_reset_email(
        to_email=user.email,
        full_name=user.full_name,
        token=raw_token,
    )
    db.commit()


def complete_password_reset(
    db: Session,
    *,
    raw_token: str,
    new_password: str,
    settings: Settings,
) -> None:
    """Atomically consume a password reset token, update password, and revoke all sessions."""
    now = datetime.now(UTC)
    token_digest = hash_token(raw_token)
    stmt = select(PasswordResetToken).where(PasswordResetToken.token_hash == token_digest)
    if _is_postgresql(db):
        stmt = stmt.with_for_update()

    token_row = db.execute(stmt).scalar_one_or_none()
    if (
        token_row is None
        or token_row.consumed_at is not None
        or token_row.revoked_at is not None
        or _ensure_utc(token_row.expires_at) <= now
    ):
        raise BadRequestException("Password reset link is invalid or has expired.")

    user = db.execute(select(User).where(User.id == token_row.user_id)).scalar_one_or_none()
    if user is None or not user.is_active:
        raise BadRequestException("Password reset link is invalid or has expired.")

    validate_password_policy(new_password, email=user.normalized_email)

    token_row.consumed_at = now
    user.password_hash = hash_password(new_password)
    user.password_changed_at = now
    user.updated_at = now

    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now, revocation_reason="password_reset")
    )
    record_audit_event(
        db,
        action="auth.password_reset_completed",
        resource_type="user",
        actor_user_id=user.id,
        resource_id=user.id,
    )
    db.commit()

    get_email_service(settings).send_password_changed_notification(
        to_email=user.email,
        full_name=user.full_name,
    )


def change_user_password(
    db: Session,
    *,
    user: User,
    current_password: str,
    new_password: str,
    settings: Settings,
) -> None:
    """Change an authenticated user's password and revoke all existing sessions."""
    if not verify_password(current_password, user.password_hash):
        raise UnauthorizedException("Current password is incorrect.", code="invalid_credentials")

    validate_password_policy(new_password, email=user.normalized_email)

    now = datetime.now(UTC)
    user.password_hash = hash_password(new_password)
    user.password_changed_at = now
    user.updated_at = now

    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now, revocation_reason="password_changed")
    )
    record_audit_event(
        db,
        action="auth.password_changed",
        resource_type="user",
        actor_user_id=user.id,
        resource_id=user.id,
    )
    db.commit()

    get_email_service(settings).send_password_changed_notification(
        to_email=user.email,
        full_name=user.full_name,
    )
