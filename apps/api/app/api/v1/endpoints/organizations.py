"""Organization workspace creation, management, switching, and ownership transfer endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import VerifiedAuthDep
from app.api.dependencies.permissions import require_header_permission, require_path_permission
from app.api.dependencies.tenant import TenantContext
from app.core.config import Settings, get_settings
from app.core.permissions import Permission
from app.db.session import get_db
from app.schemas.organization import (
    OrganizationCreateRequest,
    OrganizationListResponse,
    OrganizationSingleResponse,
    OrganizationSwitchRequest,
    OrganizationUpdateRequest,
    TransferOwnershipRequest,
)
from app.services import organization_service

router = APIRouter(prefix="/organizations", tags=["Organizations"])
DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.post(
    "",
    response_model=OrganizationSingleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new organization workspace",
)
async def create_organization(
    payload: OrganizationCreateRequest,
    db: DbDep,
    auth: VerifiedAuthDep,
    settings: SettingsDep,
) -> OrganizationSingleResponse:
    org = organization_service.create_organization(
        db,
        user=auth.user,
        name=payload.name,
        country_code=payload.country_code,
        timezone=payload.timezone,
        default_currency=payload.default_currency,
        settings=settings,
    )
    return OrganizationSingleResponse(organization=org)


@router.get(
    "",
    response_model=OrganizationListResponse,
    summary="List organizations where the authenticated user has active membership",
)
async def list_organizations(db: DbDep, auth: VerifiedAuthDep) -> OrganizationListResponse:
    orgs = organization_service.list_organizations_for_user(db, user_id=auth.user.id)
    return OrganizationListResponse(organizations=orgs)


@router.get(
    "/current",
    response_model=OrganizationSingleResponse,
    summary="Get current organization resolved from X-Organization-ID header",
)
async def get_current_organization(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_header_permission(Permission.ORGANIZATION_READ))
    ],
) -> OrganizationSingleResponse:
    org = organization_service.get_organization_detail(db, tenant=tenant)
    return OrganizationSingleResponse(organization=org)


@router.post(
    "/switch",
    response_model=OrganizationSingleResponse,
    summary="Validate membership and switch active organization workspace",
)
async def switch_organization(
    payload: OrganizationSwitchRequest,
    db: DbDep,
    auth: VerifiedAuthDep,
) -> OrganizationSingleResponse:
    org = organization_service.switch_organization(
        db, auth=auth, organization_id=payload.organization_id
    )
    return OrganizationSingleResponse(organization=org)


@router.get(
    "/{organization_id}",
    response_model=OrganizationSingleResponse,
    summary="Get organization details for an authorized member",
)
async def get_organization(
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_path_permission(Permission.ORGANIZATION_READ))
    ],
) -> OrganizationSingleResponse:
    org = organization_service.get_organization_detail(db, tenant=tenant)
    return OrganizationSingleResponse(organization=org)


@router.patch(
    "/{organization_id}",
    response_model=OrganizationSingleResponse,
    summary="Update organization workspace settings",
)
async def update_organization(
    payload: OrganizationUpdateRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext, Depends(require_path_permission(Permission.ORGANIZATION_UPDATE))
    ],
) -> OrganizationSingleResponse:
    org = organization_service.update_organization(
        db,
        tenant=tenant,
        name=payload.name,
        country_code=payload.country_code,
        timezone=payload.timezone,
        default_currency=payload.default_currency,
    )
    return OrganizationSingleResponse(organization=org)


@router.post(
    "/{organization_id}/transfer-ownership",
    response_model=OrganizationSingleResponse,
    summary="Atomically transfer organization ownership to another active member",
)
async def transfer_ownership(
    payload: TransferOwnershipRequest,
    db: DbDep,
    tenant: Annotated[
        TenantContext,
        Depends(require_path_permission(Permission.ORGANIZATION_TRANSFER_OWNERSHIP)),
    ],
) -> OrganizationSingleResponse:
    org = organization_service.transfer_ownership(
        db,
        tenant=tenant,
        target_user_id=payload.target_user_id,
        current_password=payload.current_password,
    )
    return OrganizationSingleResponse(organization=org)
