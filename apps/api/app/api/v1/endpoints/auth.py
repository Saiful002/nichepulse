"""Authentication, verification, password recovery, and session endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import CurrentAuthDep
from app.core.config import Settings, get_settings
from app.core.constants import REFRESH_COOKIE_NAME
from app.core.security import normalize_email
from app.db.session import get_db
from app.schemas.auth import (
    AuthMeResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    SessionItem,
    SessionListResponse,
    VerifyEmailRequest,
)
from app.schemas.user import UserResponse
from app.services import auth_service, user_service
from app.services.rate_limit_service import enforce_rate_limit, extract_client_ip
from app.services.token_service import clear_auth_cookies, set_auth_cookies

router = APIRouter(prefix="/auth", tags=["Authentication"])
DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.post(
    "/register",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
async def register(
    payload: RegisterRequest,
    request: Request,
    db: DbDep,
    settings: SettingsDep,
) -> MessageResponse:
    client_ip = extract_client_ip(request, settings)
    enforce_rate_limit(
        key=f"register:ip:{client_ip}",
        limit=settings.register_rate_limit_attempts,
        window_seconds=settings.register_rate_limit_window_seconds,
        settings=settings,
    )
    auth_service.register_user(
        db,
        full_name=payload.full_name,
        email=str(payload.email),
        password=payload.password,
        settings=settings,
    )
    return MessageResponse(message="If this email is eligible, a verification link has been sent.")


@router.post(
    "/verify-email",
    response_model=MessageResponse,
    summary="Verify email address using single-use token",
)
async def verify_email(payload: VerifyEmailRequest, db: DbDep) -> MessageResponse:
    auth_service.verify_email_token(db, raw_token=payload.token)
    return MessageResponse(message="Email address verified successfully.")


@router.post(
    "/resend-verification",
    response_model=MessageResponse,
    summary="Resend email verification link",
)
async def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    db: DbDep,
    settings: SettingsDep,
) -> MessageResponse:
    client_ip = extract_client_ip(request, settings)
    norm_email = normalize_email(str(payload.email))
    enforce_rate_limit(
        key=f"resend_verify:{client_ip}:{norm_email}",
        limit=settings.resend_verification_rate_limit_attempts,
        window_seconds=settings.resend_verification_rate_limit_window_seconds,
        settings=settings,
    )
    auth_service.resend_verification_email(db, email=norm_email, settings=settings)
    return MessageResponse(
        message="If an unverified account exists for this email, a verification link has been sent."
    )


@router.post(
    "/login",
    response_model=AuthMeResponse,
    summary="Authenticate user and issue HttpOnly session cookies",
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
) -> AuthMeResponse:
    client_ip = extract_client_ip(request, settings)
    norm_email = normalize_email(str(payload.email))
    enforce_rate_limit(
        key=f"login:{client_ip}:{norm_email}",
        limit=settings.login_rate_limit_attempts,
        window_seconds=settings.login_rate_limit_window_seconds,
        settings=settings,
    )
    issued = auth_service.login_user(
        db,
        email=norm_email,
        password=payload.password,
        user_agent=request.headers.get("user-agent"),
        settings=settings,
    )
    set_auth_cookies(
        response,
        access_token=issued.access_token,
        refresh_token=issued.refresh_token,
        csrf_token=issued.csrf_token,
        settings=settings,
    )
    memberships = user_service.list_user_memberships(db, user_id=issued.user.id)
    return AuthMeResponse(
        user=UserResponse.model_validate(issued.user),
        memberships=memberships,
    )


@router.post(
    "/refresh",
    response_model=MessageResponse,
    summary="Rotate refresh token and issue a fresh access token",
)
async def refresh(
    request: Request,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
) -> MessageResponse:
    client_ip = extract_client_ip(request, settings)
    enforce_rate_limit(
        key=f"refresh:ip:{client_ip}",
        limit=settings.refresh_rate_limit_attempts,
        window_seconds=settings.refresh_rate_limit_window_seconds,
        settings=settings,
    )
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    try:
        issued = auth_service.refresh_session(
            db,
            raw_refresh_token=raw_refresh,
            user_agent=request.headers.get("user-agent"),
            settings=settings,
        )
    except Exception:
        clear_auth_cookies(response, settings)
        raise

    set_auth_cookies(
        response,
        access_token=issued.access_token,
        refresh_token=issued.refresh_token,
        csrf_token=issued.csrf_token,
        settings=settings,
    )
    return MessageResponse(message="Session refreshed.")


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Revoke current session and clear cookies",
)
async def logout(
    response: Response,
    db: DbDep,
    auth: CurrentAuthDep,
    settings: SettingsDep,
) -> MessageResponse:
    auth_service.logout_session(db, session=auth.session)
    clear_auth_cookies(response, settings)
    return MessageResponse(message="Signed out successfully.")


@router.post(
    "/logout-all",
    response_model=MessageResponse,
    summary="Revoke all active sessions for the authenticated user",
)
async def logout_all(
    response: Response,
    db: DbDep,
    auth: CurrentAuthDep,
    settings: SettingsDep,
) -> MessageResponse:
    auth_service.logout_all_sessions(db, user_id=auth.user.id)
    clear_auth_cookies(response, settings)
    return MessageResponse(message="All sessions have been signed out.")


@router.get(
    "/me",
    response_model=AuthMeResponse,
    summary="Return authenticated user profile and active memberships",
)
async def auth_me(db: DbDep, auth: CurrentAuthDep) -> AuthMeResponse:
    memberships = user_service.list_user_memberships(db, user_id=auth.user.id)
    return AuthMeResponse(
        user=UserResponse.model_validate(auth.user),
        memberships=memberships,
    )


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    summary="Initiate non-enumerating password reset flow",
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: DbDep,
    settings: SettingsDep,
) -> MessageResponse:
    client_ip = extract_client_ip(request, settings)
    norm_email = normalize_email(str(payload.email))
    enforce_rate_limit(
        key=f"forgot_pw:{client_ip}:{norm_email}",
        limit=settings.password_reset_rate_limit_attempts,
        window_seconds=settings.password_reset_rate_limit_window_seconds,
        settings=settings,
    )
    auth_service.request_password_reset(db, email=norm_email, settings=settings)
    return MessageResponse(
        message="If an account matches this email, password reset instructions have been sent."
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    summary="Complete password reset using single-use reset token",
)
async def reset_password(
    payload: ResetPasswordRequest,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
) -> MessageResponse:
    auth_service.complete_password_reset(
        db,
        raw_token=payload.token,
        new_password=payload.new_password,
        settings=settings,
    )
    clear_auth_cookies(response, settings)
    return MessageResponse(
        message="Password has been reset. Please sign in with your new password."
    )


@router.post(
    "/change-password",
    response_model=MessageResponse,
    summary="Change authenticated user's password and revoke existing sessions",
)
async def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    db: DbDep,
    auth: CurrentAuthDep,
    settings: SettingsDep,
) -> MessageResponse:
    auth_service.change_user_password(
        db,
        user=auth.user,
        current_password=payload.current_password,
        new_password=payload.new_password,
        settings=settings,
    )
    clear_auth_cookies(response, settings)
    return MessageResponse(message="Password changed successfully. Please sign in again.")


@router.get(
    "/sessions",
    response_model=SessionListResponse,
    summary="List active sessions for the authenticated user",
)
async def list_sessions(db: DbDep, auth: CurrentAuthDep) -> SessionListResponse:
    sessions = auth_service.list_active_sessions(db, user_id=auth.user.id)
    return SessionListResponse(
        sessions=[
            SessionItem(
                id=s.id,
                user_agent_summary=s.user_agent_summary,
                created_at=s.created_at,
                last_used_at=s.last_used_at,
                expires_at=s.expires_at,
                is_current=(s.id == auth.session.id),
            )
            for s in sessions
        ]
    )


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke a specific session owned by the authenticated user",
)
async def revoke_session(
    session_id: Annotated[uuid.UUID, Path()],
    response: Response,
    db: DbDep,
    auth: CurrentAuthDep,
    settings: SettingsDep,
) -> Response:
    auth_service.revoke_specific_session(db, user_id=auth.user.id, session_id=session_id)
    if session_id == auth.session.id:
        clear_auth_cookies(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
