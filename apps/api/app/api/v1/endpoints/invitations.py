"""Organization invitation creation, listing, revocation, and acceptance endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import VerifiedAuthDep
from app.api.dependencies.permissions import require_path_permission
from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings, get_settings
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.invitation import (
    InvitationAcceptRequest,
    InvitationCreateRequest,
    InvitationListResponse,
    InvitationSingleResponse,
)
from app.schemas.organization import OrganizationSingleResponse
from app.services import invitation_service
from app.services.rate_limit_service import enforce_rate_limit

router = APIRouter(tags=["Invitations"])
DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.post(
    "/organizations/{organization_id}/invitations",
    response_model=InvitationSingleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Invite a user to join the organization",
)
async def create_invitation(
    payload: InvitationCreateRequest,
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_path_permission(Permission.MEMBERS_INVITE))],
    settings: SettingsDep,
) -> InvitationSingleResponse:
    enforce_rate_limit(
        key=f"invite:org:{tenant.organization_id}",
        limit=settings.invitation_rate_limit_attempts,
        window_seconds=settings.invitation_rate_limit_window_seconds,
        settings=settings,
    )
    invitation, _ = invitation_service.create_invitation(
        db,
        tenant=tenant,
        email=str(payload.email),
        role=payload.role,
        settings=settings,
    )
    return InvitationSingleResponse(invitation=invitation)


@router.get(
    "/organizations/{organization_id}/invitations",
    response_model=InvitationListResponse,
    summary="List organization invitations",
)
async def list_invitations(
    db: DbDep,
    tenant: Annotated[TenantContext, Depends(require_path_permission(Permission.MEMBERS_READ))],
) -> InvitationListResponse:
    invitations = invitation_service.list_invitations(db, tenant=tenant)
    return InvitationListResponse(invitations=invitations)


@router.delete(
    "/organizations/{organization_id}/invitations/{invitation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke a pending organization invitation",
)
async def revoke_invitation(
    invitation_id: Annotated[uuid.UUID, Path()],
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_path_permission(Permission.INVITATIONS_REVOKE))
    ],
) -> Response:
    invitation_service.revoke_invitation(db, tenant=tenant, invitation_id=invitation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/invitations/accept",
    response_model=OrganizationSingleResponse,
    summary="Accept a workspace invitation using a single-use token",
)
async def accept_invitation(
    payload: InvitationAcceptRequest,
    db: DbDep,
    auth: VerifiedAuthDep,
) -> OrganizationSingleResponse:
    org = invitation_service.accept_invitation(db, auth=auth, raw_token=payload.token)
    return OrganizationSingleResponse(organization=org)
