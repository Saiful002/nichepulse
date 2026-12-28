"""Organization team member listing, role update, and removal endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies.permissions import require_path_permission
from app.api.dependencies.tenant import TenantContext
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.membership import (
    MemberListResponse,
    MemberRoleUpdateRequest,
    MemberSingleResponse,
)
from app.services import membership_service

router = APIRouter(prefix="/organizations/{organization_id}/members", tags=["Members"])
DbDep = Annotated[Session, Depends(get_db)]


@router.get(
    "",
    response_model=MemberListResponse,
    summary="List active members in the organization",
)
async def list_members(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_path_permission(Permission.MEMBERS_READ))],
) -> MemberListResponse:
    members = membership_service.list_members(db, tenant=tenant)
    return MemberListResponse(members=members)


@router.patch(
    "/{member_id}",
    response_model=MemberSingleResponse,
    summary="Update an organization member's role",
)
async def update_member_role(
    member_id: Annotated[uuid.UUID, Path()],
    payload: MemberRoleUpdateRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_path_permission(Permission.MEMBERS_UPDATE_ROLE))
    ],
) -> MemberSingleResponse:
    member = membership_service.update_member_role(
        db,
        tenant=tenant,
        member_id=member_id,
        new_role=payload.role,
    )
    return MemberSingleResponse(member=member)


@router.delete(
    "/{member_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a member from the organization",
)
async def remove_member(
    member_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_path_permission(Permission.MEMBERS_REMOVE))],
) -> Response:
    membership_service.remove_member(db, tenant=tenant, member_id=member_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
