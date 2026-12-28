"""Google and GitHub OAuth 2.0 endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AppException
from app.core.security import constant_time_equals, generate_opaque_token
from app.db.session import get_db
from app.services import oauth_service, user_service
from app.services.token_service import set_auth_cookies

router = APIRouter(prefix="/auth/oauth", tags=["OAuth"])
DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

OAUTH_STATE_COOKIE = "np_oauth_state"


@router.get("/providers", summary="Return configured OAuth providers (Google, GitHub)")
async def list_oauth_providers(settings: SettingsDep) -> dict[str, object]:
    return {
        "success": True,
        "providers": oauth_service.get_oauth_provider_status(settings),
    }


@router.get("/{provider}/login", summary="Start OAuth 2.0 login flow for Google or GitHub")
async def oauth_login(
    provider: Annotated[str, Path()],
    settings: SettingsDep,
) -> RedirectResponse:
    provider_lower = provider.lower()
    if provider_lower not in oauth_service.SUPPORTED_OAUTH_PROVIDERS:
        return RedirectResponse(
            url=f"{settings.frontend_url.rstrip('/')}/login?oauth_error=unsupported_provider",
            status_code=302,
        )

    state = generate_opaque_token(32)
    try:
        auth_url = oauth_service.build_authorization_url(
            provider=provider_lower,
            state=state,
            settings=settings,
        )
    except AppException:
        return RedirectResponse(
            url=(
                f"{settings.frontend_url.rstrip('/')}/login"
                f"?oauth_error={provider_lower}_not_configured"
            ),
            status_code=302,
        )

    redirect = RedirectResponse(url=auth_url, status_code=302)
    redirect.set_cookie(
        key=OAUTH_STATE_COOKIE,
        value=f"{provider_lower}:{state}",
        max_age=600,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
        path="/api/v1/auth/oauth",
    )
    return redirect


@router.get("/{provider}/callback", summary="Complete OAuth 2.0 callback for Google or GitHub")
async def oauth_callback(
    provider: Annotated[str, Path()],
    request: Request,
    db: DbDep,
    settings: SettingsDep,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
) -> RedirectResponse:
    provider_lower = provider.lower()
    login_base = f"{settings.frontend_url.rstrip('/')}/login"

    if error or not code or not state:
        return RedirectResponse(url=f"{login_base}?oauth_error=access_denied", status_code=302)

    expected_cookie = request.cookies.get(OAUTH_STATE_COOKIE)
    expected_value = f"{provider_lower}:{state}"
    if not expected_cookie or not constant_time_equals(expected_cookie, expected_value):
        return RedirectResponse(url=f"{login_base}?oauth_error=invalid_state", status_code=302)

    try:
        profile = await oauth_service.exchange_code_for_profile(
            provider=provider_lower,
            code=code,
            settings=settings,
        )
        issued = oauth_service.complete_oauth_login(
            db,
            profile=profile,
            user_agent=request.headers.get("user-agent"),
            settings=settings,
        )
        memberships = user_service.list_user_memberships(db, user_id=issued.user.id)
    except AppException as exc:
        return RedirectResponse(
            url=f"{login_base}?oauth_error={exc.code}",
            status_code=302,
        )

    destination = (
        f"{settings.frontend_url.rstrip('/')}/dashboard"
        if memberships
        else f"{settings.frontend_url.rstrip('/')}/onboarding/create-workspace"
    )
    response = RedirectResponse(url=destination, status_code=302)
    response.delete_cookie(key=OAUTH_STATE_COOKIE, path="/api/v1/auth/oauth")
    set_auth_cookies(
        response,
        access_token=issued.access_token,
        refresh_token=issued.refresh_token,
        csrf_token=issued.csrf_token,
        settings=settings,
    )
    return response
