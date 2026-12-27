"""Health and readiness endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings
from app.db.health import check_postgres_health, check_redis_health
from app.schemas.common import HealthResponse, ReadinessResponse

router = APIRouter()
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Application liveness check",
)
async def get_health(settings: SettingsDep) -> HealthResponse:
    """Return basic application liveness status."""
    return HealthResponse(
        success=True,
        application=settings.app_name,
        version=settings.app_version,
        status="healthy",
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    responses={
        status.HTTP_200_OK: {"model": ReadinessResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse},
    },
    summary="Application readiness check",
)
async def get_readiness(settings: SettingsDep) -> JSONResponse:
    """Verify PostgreSQL and Redis connectivity and report readiness."""
    postgres_status = check_postgres_health(settings)
    redis_status = check_redis_health(settings)

    all_healthy = postgres_status.status == "healthy" and redis_status.status == "healthy"
    payload = ReadinessResponse(
        success=all_healthy,
        application=settings.app_name,
        version=settings.app_version,
        status="ready" if all_healthy else "degraded",
        checks={
            "postgres": postgres_status,
            "redis": redis_status,
        },
    )
    http_status = status.HTTP_200_OK if all_healthy else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=http_status, content=payload.model_dump())
