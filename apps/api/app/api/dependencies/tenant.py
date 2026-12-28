"""Tenant context resolution dependency with PostgreSQL RLS binding."""

import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, Path, Request
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, get_verified_auth
from app.core.constants import (
    ORG_ID_HEADER_NAME,
    MembershipStatus,
    OrganizationRole,
    OrganizationStatus,
)
from app.core.exceptions import BadRequestException, ForbiddenException
from app.core.permissions import Permission, get_permissions_for_role
from app.db.session import get_db
from app.db.tenant_context import set_tenant_context
from app.models.membership import OrganizationMember
from app.models.organization import Organization
from app.models.session import AuthSession
from app.models.user import User


@dataclass(frozen=True)
class TenantContext:
    user: User
    session: AuthSession
    organization_id: uuid.UUID
    member_id: uuid.UUID
    role: OrganizationRole
    permissions: frozenset[Permission]


def _lookup_membership(
    db: Session, *, user_id: uuid.UUID, organization_id: uuid.UUID
) -> tuple[uuid.UUID, str, str, str] | None:
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        row = db.execute(
            text(
                "SELECT member_id, role, member_status, org_status "
                "FROM verify_user_membership(:user_id, :org_id)"
            ),
            {"user_id": str(user_id), "org_id": str(organization_id)},
        ).first()
        if row is None:
            return None
        return (uuid.UUID(str(row[0])), str(row[1]), str(row[2]), str(row[3]))

    row = db.execute(
        select(
            OrganizationMember.id,
            OrganizationMember.role,
            OrganizationMember.status,
            Organization.status,
        )
        .join(Organization, Organization.id == OrganizationMember.organization_id)
        .where(
            OrganizationMember.user_id == user_id,
            OrganizationMember.organization_id == organization_id,
        )
    ).first()
    if row is None:
        return None
    return (row[0], str(row[1]), str(row[2]), str(row[3]))


def resolve_tenant_for_org(
    *,
    db: Session,
    auth: AuthContext,
    organization_id: uuid.UUID,
) -> TenantContext:
    """Validate active membership & active org, then bind PostgreSQL transaction-local RLS."""
    set_tenant_context(db, user_id=auth.user.id)
    membership = _lookup_membership(db, user_id=auth.user.id, organization_id=organization_id)
    if membership is None:
        raise ForbiddenException(
            "You do not have access to this organization.",
            code="tenant_access_denied",
        )

    member_id, role_str, member_status, org_status = membership
    if org_status != OrganizationStatus.ACTIVE.value:
        raise ForbiddenException(
            "This organization is not active.",
            code="organization_inactive",
        )
    if member_status != MembershipStatus.ACTIVE.value:
        raise ForbiddenException(
            "Your membership in this organization is not active.",
            code="membership_inactive",
        )

    role = OrganizationRole(role_str)
    permissions = get_permissions_for_role(role)
    set_tenant_context(db, organization_id=organization_id, user_id=auth.user.id)

    return TenantContext(
        user=auth.user,
        session=auth.session,
        organization_id=organization_id,
        member_id=member_id,
        role=role,
        permissions=permissions,
    )


def get_tenant_from_path(
    request: Request,
    organization_id: Annotated[uuid.UUID, Path()],
    db: Annotated[Session, Depends(get_db)],
    auth: Annotated[AuthContext, Depends(get_verified_auth)],
    x_organization_id: Annotated[str | None, Header(alias=ORG_ID_HEADER_NAME)] = None,
) -> TenantContext:
    """Resolve tenant from path parameter and require header match if also supplied."""
    if x_organization_id:
        try:
            header_uuid = uuid.UUID(x_organization_id)
        except ValueError as exc:
            raise BadRequestException("Invalid X-Organization-ID header format.") from exc
        if header_uuid != organization_id:
            raise BadRequestException(
                "X-Organization-ID header does not match route organization_id."
            )
    return resolve_tenant_for_org(db=db, auth=auth, organization_id=organization_id)


def get_tenant_from_header(
    db: Annotated[Session, Depends(get_db)],
    auth: Annotated[AuthContext, Depends(get_verified_auth)],
    x_organization_id: Annotated[str | None, Header(alias=ORG_ID_HEADER_NAME)] = None,
) -> TenantContext:
    """Resolve tenant from X-Organization-ID header."""
    if not x_organization_id:
        raise BadRequestException(f"Missing required {ORG_ID_HEADER_NAME} header.")
    try:
        org_uuid = uuid.UUID(x_organization_id)
    except ValueError as exc:
        raise BadRequestException("Invalid X-Organization-ID header format.") from exc
    return resolve_tenant_for_org(db=db, auth=auth, organization_id=org_uuid)


PathTenantDep = Annotated[TenantContext, Depends(get_tenant_from_path)]
HeaderTenantDep = Annotated[TenantContext, Depends(get_tenant_from_header)]
