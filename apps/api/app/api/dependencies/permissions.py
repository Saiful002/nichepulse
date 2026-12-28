"""Permission enforcement FastAPI dependencies."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends

from app.api.dependencies.auth import AuthContext, get_verified_auth
from app.api.dependencies.tenant import TenantContext, get_tenant_from_header, get_tenant_from_path
from app.core.exceptions import ForbiddenException
from app.core.permissions import Permission, PlatformPermission, has_platform_permission


def require_platform_permission(permission: PlatformPermission) -> Callable[..., AuthContext]:
    """Enforce a global platform-admin permission (never inherited from workspace roles)."""

    def dependency(
        auth: Annotated[AuthContext, Depends(get_verified_auth)],
    ) -> AuthContext:
        if not has_platform_permission(auth.user.platform_role, permission):
            raise ForbiddenException(
                "Platform administrator privileges are required for this action.",
                code="platform_admin_required",
            )
        return auth

    return dependency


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
