"""Security headers and cookie-authenticated CSRF/Origin protection middleware."""

from urllib.parse import urlparse

from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.config import get_settings
from app.core.constants import (
    ACCESS_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    REFRESH_COOKIE_NAME,
)
from app.core.logging import request_id_ctx
from app.core.security import constant_time_equals

_STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_NO_STORE_PREFIXES = (
    "/api/v1/auth",
    "/api/v1/users",
    "/api/v1/organizations",
    "/api/v1/invitations",
    "/api/v1/billing",
)


def _extract_origin(value: str | None) -> str | None:
    if not value:
        return None
    parsed = urlparse(value)
    if not parsed.scheme or not parsed.netloc:
        return None
    return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")


def _csrf_error(request: Request, message: str) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None) or request_id_ctx.get()
    return JSONResponse(
        status_code=403,
        content={
            "success": False,
            "error": {
                "code": "csrf_validation_failed",
                "message": message,
                "request_id": request_id,
            },
        },
    )


class SecurityHeadersAndCSRFMiddleware(BaseHTTPMiddleware):
    """Apply hardened HTTP headers and enforce Origin + CSRF double-submit checks."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        settings = get_settings()

        is_webhook = request.url.path.startswith("/api/v1/billing/webhooks/")
        is_internal = request.url.path.startswith("/api/v1/internal/")
        if (
            settings.csrf_enabled
            and request.method in _STATE_CHANGING_METHODS
            and not is_webhook
            and not is_internal
        ):
            origin = _extract_origin(request.headers.get("origin"))
            referer_origin = _extract_origin(request.headers.get("referer"))
            request_origin = origin or referer_origin

            if request_origin and request_origin not in settings.allowed_origins_list:
                return _csrf_error(request, "Request origin is not permitted.")

            has_auth_cookie = bool(
                request.cookies.get(ACCESS_COOKIE_NAME) or request.cookies.get(REFRESH_COOKIE_NAME)
            )
            if has_auth_cookie:
                csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
                csrf_header = request.headers.get(CSRF_HEADER_NAME)
                if (
                    not csrf_cookie
                    or not csrf_header
                    or not constant_time_equals(csrf_cookie, csrf_header)
                ):
                    return _csrf_error(request, "Missing or invalid CSRF token.")

        response = await call_next(request)

        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = (
                "max-age=63072000; includeSubDomains; preload"
            )
        if request.url.path.startswith(_NO_STORE_PREFIXES):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"

        return response
