"""Shared Pydantic response schemas."""

from typing import Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str
    field_errors: list[dict[str, Any]] | None = None


class ErrorResponse(BaseModel):
    success: bool = False
    error: ErrorDetail


class HealthResponse(BaseModel):
    success: bool
    application: str
    version: str
    status: str


class DependencyStatus(BaseModel):
    status: str
    latency_ms: float | None = None
    detail: str | None = None


class ReadinessResponse(BaseModel):
    success: bool
    application: str
    version: str
    status: str
    checks: dict[str, DependencyStatus]
