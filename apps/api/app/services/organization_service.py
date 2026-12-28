"""Organization workspace creation, management, switching, and ownership transfer service."""

import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext
from app.api.dependencies.tenant import TenantContext, resolve_tenant_for_org
from app.core.config import Settings
from app.core.constants import MembershipStatus, OrganizationRole, OrganizationStatus
from app.core.exceptions import (
    BadRequestException,
    ForbiddenException,
    NotFoundException,
    UnauthorizedException,
)
from app.core.permissions import get_permissions_for_role
from app.core.security import generate_workspace_slug, verify_password
from app.db.tenant_context import set_tenant_context
from app.models.membership import OrganizationMember
from app.models.organization import Organization
from app.models.user import User
from app.schemas.organization import OrganizationResponse
from app.services.audit_service import record_audit_event


def _is_postgresql(db: Session) -> bool:
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "postgresql"


def _count_owned_organizations(db: Session, *, user_id: uuid.UUID) -> int:
    set_tenant_context(db, user_id=user_id)
    if _is_postgresql(db):
        val = db.execute(
            text("SELECT count_user_owned_organizations(:user_id)"),
            {"user_id": str(user_id)},
        ).scalar_one()
        return int(val or 0)
    val = db.execute(
        select(func.count(Organization.id)).where(
            Organization.owner_user_id == user_id,
            Organization.status == OrganizationStatus.ACTIVE.value,
        )
    ).scalar_one()
    return int(val or 0)


def create_organization(
    db: Session,
    *,
    user: User,
    name: str,
    country_code: str,
    timezone: str,
    default_currency: str,
    settings: Settings,
) -> OrganizationResponse:
    """Create a workspace and owner membership atomically under PostgreSQL RLS."""
    owned_count = _count_owned_organizations(db, user_id=user.id)
    if owned_count >= settings.max_workspaces_per_user:
        raise BadRequestException(
            f"Workspace limit reached ({settings.max_workspaces_per_user} per user)."
        )

    base_slug = generate_workspace_slug(name)
    now = datetime.now(UTC)

    for attempt in range(5):
        slug = base_slug if attempt == 0 else f"{base_slug}-{secrets.token_hex(3)}"
        org_id = uuid.uuid4()
        try:
            # Bind transaction-local tenant context to the new org_id before INSERT so RLS passes
            set_tenant_context(db, organization_id=org_id, user_id=user.id)
            org = Organization(
                id=org_id,
                name=name.strip(),
                slug=slug,
                owner_user_id=user.id,
                status=OrganizationStatus.ACTIVE.value,
                timezone=timezone,
                country_code=country_code,
                default_currency=default_currency,
                created_at=now,
                updated_at=now,
            )
            member = OrganizationMember(
                organization_id=org_id,
                user_id=user.id,
                role=OrganizationRole.OWNER.value,
                status=MembershipStatus.ACTIVE.value,
                joined_at=now,
                created_at=now,
                updated_at=now,
            )
            db.add(org)
            db.add(member)
            db.flush()

            record_audit_event(
                db,
                action="organization.created",
                resource_type="organization",
                actor_user_id=user.id,
                organization_id=org_id,
                resource_id=org_id,
                metadata={"slug": slug},
            )
            db.commit()
            return OrganizationResponse(
                id=org.id,
                name=org.name,
                slug=org.slug,
                owner_user_id=org.owner_user_id,
                status=org.status,
                timezone=org.timezone,
                country_code=org.country_code,
                default_currency=org.default_currency,
                created_at=org.created_at,
                updated_at=org.updated_at,
                current_user_role=OrganizationRole.OWNER.value,
                permissions=sorted(
                    p.value for p in get_permissions_for_role(OrganizationRole.OWNER)
                ),
                member_count=1,
            )
        except IntegrityError:
            db.rollback()
            if attempt == 4:
                raise

    raise BadRequestException("Could not allocate a unique workspace slug.")


def list_organizations_for_user(db: Session, *, user_id: uuid.UUID) -> list[OrganizationResponse]:
    """List only active organizations where the user has an active membership."""
    set_tenant_context(db, user_id=user_id)
    if _is_postgresql(db):
        rows = db.execute(
            text(
                "SELECT organization_id, name, slug, owner_user_id, status, timezone, "
                "country_code, default_currency, created_at, updated_at, role "
                "FROM list_user_organizations(:user_id)"
            ),
            {"user_id": str(user_id)},
        ).all()
        return [
            OrganizationResponse(
                id=uuid.UUID(str(r[0])),
                name=str(r[1]),
                slug=str(r[2]),
                owner_user_id=uuid.UUID(str(r[3])),
                status=str(r[4]),
                timezone=str(r[5]),
                country_code=str(r[6]),
                default_currency=str(r[7]),
                created_at=r[8],
                updated_at=r[9],
                current_user_role=str(r[10]),
                permissions=sorted(p.value for p in get_permissions_for_role(str(r[10]))),
            )
            for r in rows
        ]

    rows = db.execute(
        select(Organization, OrganizationMember.role)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(
            OrganizationMember.user_id == user_id,
            OrganizationMember.status == MembershipStatus.ACTIVE.value,
            Organization.status == OrganizationStatus.ACTIVE.value,
        )
        .order_by(Organization.created_at.asc())
    ).all()
    return [
        OrganizationResponse(
            id=org.id,
            name=org.name,
            slug=org.slug,
            owner_user_id=org.owner_user_id,
            status=org.status,
            timezone=org.timezone,
            country_code=org.country_code,
            default_currency=org.default_currency,
            created_at=org.created_at,
            updated_at=org.updated_at,
            current_user_role=role,
            permissions=sorted(p.value for p in get_permissions_for_role(role)),
        )
        for org, role in rows
    ]


def get_organization_detail(db: Session, *, tenant: TenantContext) -> OrganizationResponse:
    """Return workspace details and active member count under active tenant context."""
    org = db.execute(
        select(Organization).where(Organization.id == tenant.organization_id)
    ).scalar_one_or_none()
    if org is None:
        raise NotFoundException("Organization not found.")

    member_count = db.execute(
        select(func.count(OrganizationMember.id)).where(
            OrganizationMember.organization_id == tenant.organization_id,
            OrganizationMember.status == MembershipStatus.ACTIVE.value,
        )
    ).scalar_one()

    return OrganizationResponse(
        id=org.id,
        name=org.name,
        slug=org.slug,
        owner_user_id=org.owner_user_id,
        status=org.status,
        timezone=org.timezone,
        country_code=org.country_code,
        default_currency=org.default_currency,
        created_at=org.created_at,
        updated_at=org.updated_at,
        current_user_role=tenant.role.value,
        permissions=sorted(p.value for p in tenant.permissions),
        member_count=int(member_count or 0),
    )


def update_organization(
    db: Session,
    *,
    tenant: TenantContext,
    name: str | None = None,
    country_code: str | None = None,
    timezone: str | None = None,
    default_currency: str | None = None,
) -> OrganizationResponse:
    """Update permitted workspace settings for an authorized actor."""
    org = db.execute(
        select(Organization).where(Organization.id == tenant.organization_id)
    ).scalar_one_or_none()
    if org is None:
        raise NotFoundException("Organization not found.")

    changed_fields: list[str] = []
    if name is not None and name != org.name:
        org.name = name
        changed_fields.append("name")
    if country_code is not None and country_code != org.country_code:
        org.country_code = country_code
        changed_fields.append("country_code")
    if timezone is not None and timezone != org.timezone:
        org.timezone = timezone
        changed_fields.append("timezone")
    if default_currency is not None and default_currency != org.default_currency:
        org.default_currency = default_currency
        changed_fields.append("default_currency")

    org.updated_at = datetime.now(UTC)
    record_audit_event(
        db,
        action="organization.updated",
        resource_type="organization",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=tenant.organization_id,
        metadata={"changed_fields": changed_fields},
    )
    db.commit()
    return get_organization_detail(db, tenant=tenant)


def switch_organization(
    db: Session, *, auth: AuthContext, organization_id: uuid.UUID
) -> OrganizationResponse:
    """Validate active membership in the requested organization and return its context."""
    tenant = resolve_tenant_for_org(db=db, auth=auth, organization_id=organization_id)
    return get_organization_detail(db, tenant=tenant)


def transfer_ownership(
    db: Session,
    *,
    tenant: TenantContext,
    target_user_id: uuid.UUID,
    current_password: str,
) -> OrganizationResponse:
    """Atomically transfer organization ownership with password re-verification and row locking."""
    if tenant.role != OrganizationRole.OWNER:
        raise ForbiddenException(
            "Only the current organization owner can transfer ownership.",
            code="owner_required",
        )
    if not verify_password(current_password, tenant.user.password_hash):
        raise UnauthorizedException("Current password is incorrect.", code="invalid_credentials")
    if target_user_id == tenant.user.id:
        raise BadRequestException("Target user is already the organization owner.")

    org_stmt = select(Organization).where(Organization.id == tenant.organization_id)
    if _is_postgresql(db):
        org_stmt = org_stmt.with_for_update()
    org = db.execute(org_stmt).scalar_one_or_none()
    if org is None:
        raise NotFoundException("Organization not found.")

    members_stmt = select(OrganizationMember).where(
        OrganizationMember.organization_id == tenant.organization_id,
        OrganizationMember.user_id.in_([tenant.user.id, target_user_id]),
    )
    if _is_postgresql(db):
        members_stmt = members_stmt.with_for_update()
    members = {m.user_id: m for m in db.execute(members_stmt).scalars().all()}

    current_owner_member = members.get(tenant.user.id)
    target_member = members.get(target_user_id)

    if (
        current_owner_member is None
        or current_owner_member.role != OrganizationRole.OWNER.value
        or current_owner_member.status != MembershipStatus.ACTIVE.value
    ):
        raise ForbiddenException("Active ownership could not be verified.")

    if target_member is None or target_member.status != MembershipStatus.ACTIVE.value:
        raise BadRequestException("Target user must be an active member of this organization.")

    now = datetime.now(UTC)
    # Demote current owner first so the single-active-owner unique index stays valid
    current_owner_member.role = OrganizationRole.ADMIN.value
    current_owner_member.updated_at = now
    db.flush()

    target_member.role = OrganizationRole.OWNER.value
    target_member.updated_at = now
    org.owner_user_id = target_user_id
    org.updated_at = now

    record_audit_event(
        db,
        action="organization.ownership_transferred",
        resource_type="organization",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=tenant.organization_id,
        metadata={
            "previous_owner_id": str(tenant.user.id),
            "new_owner_id": str(target_user_id),
        },
    )
    db.commit()

    # Re-resolve tenant context for updated role (now admin)
    updated_tenant = TenantContext(
        user=tenant.user,
        session=tenant.session,
        organization_id=tenant.organization_id,
        member_id=tenant.member_id,
        role=OrganizationRole.ADMIN,
        permissions=get_permissions_for_role(OrganizationRole.ADMIN),
    )
    return get_organization_detail(db, tenant=updated_tenant)
