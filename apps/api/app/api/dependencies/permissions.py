"""Permission enforcement FastAPI dependencies."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends

from app.api.dependencies.tenant import TenantContext, get_tenant_from_header, get_tenant_from_path
from app.core.exceptions import ForbiddenException
from app.core.permissions import Permission


def require_path_permission(permission: Permission) -> Callable[..., TenantContext]:
    """Enforce a required permission on a route-scoped organization endpoint."""

    def dependency(
        tenant: Annotated[TenantContext, Depends(get_tenant_from_path)],
    ) -> TenantContext:
        if permission not in tenant.permissions:
            raise ForbiddenException(
                f"Missing required permission: {permission.value}",
                code="insufficient_permissions",
            )
        return tenant

    return dependency


def require_header_permission(permission: Permission) -> Callable[..., TenantContext]:
    """Enforce a required permission on a header-scoped organization endpoint."""

    def dependency(
        tenant: Annotated[TenantContext, Depends(get_tenant_from_header)],
    ) -> TenantContext:
        if permission not in tenant.permissions:
            raise ForbiddenException(
                f"Missing required permission: {permission.value}",
                code="insufficient_permissions",
            )
        return tenant

    return dependency
