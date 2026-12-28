"""Organization team membership listing, role updates, and removal service."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies.tenant import TenantContext
from app.core.constants import MembershipStatus, OrganizationRole
from app.core.exceptions import BadRequestException, ForbiddenException, NotFoundException
from app.core.permissions import can_assign_role, can_manage_target_member
from app.models.membership import OrganizationMember
from app.models.user import User
from app.schemas.membership import MemberResponse
from app.services.audit_service import record_audit_event


def list_members(db: Session, *, tenant: TenantContext) -> list[MemberResponse]:
    """List active members of the authorized organization."""
    rows = db.execute(
        select(OrganizationMember, User)
        .join(User, User.id == OrganizationMember.user_id)
        .where(
            OrganizationMember.organization_id == tenant.organization_id,
            OrganizationMember.status == MembershipStatus.ACTIVE.value,
        )
        .order_by(OrganizationMember.joined_at.asc())
    ).all()

    return [
        MemberResponse(
            id=member.id,
            organization_id=member.organization_id,
            user_id=member.user_id,
            full_name=user.full_name,
            email=user.email,
            role=member.role,
            status=member.status,
            joined_at=member.joined_at,
        )
        for member, user in rows
    ]


def update_member_role(
    db: Session,
    *,
    tenant: TenantContext,
    member_id: uuid.UUID,
    new_role: OrganizationRole,
) -> MemberResponse:
    """Update a member's organization role with strict anti-escalation checks."""
    if new_role == OrganizationRole.OWNER:
        raise ForbiddenException(
            "Owner role cannot be assigned here. Use ownership transfer instead.",
            code="owner_role_forbidden",
        )

    row = db.execute(
        select(OrganizationMember, User)
        .join(User, User.id == OrganizationMember.user_id)
        .where(
            OrganizationMember.id == member_id,
            OrganizationMember.organization_id == tenant.organization_id,
            OrganizationMember.status == MembershipStatus.ACTIVE.value,
        )
    ).first()
    if row is None:
        raise NotFoundException("Member not found in this organization.")

    member, user = row
    target_current_role = OrganizationRole(member.role)

    if member.user_id == tenant.user.id:
        raise BadRequestException("You cannot modify your own organization role.")

    if not can_manage_target_member(tenant.role, target_current_role):
        raise ForbiddenException(
            "You do not have permission to modify this member's role.",
            code="role_modification_forbidden",
        )

    if not can_assign_role(tenant.role, new_role):
        raise ForbiddenException(
            f"Your role ({tenant.role.value}) cannot assign the {new_role.value} role.",
            code="role_escalation_forbidden",
        )

    previous_role = member.role
    member.role = new_role.value
    member.updated_at = datetime.now(UTC)

    record_audit_event(
        db,
        action="member.role_changed",
        resource_type="organization_member",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=member.id,
        metadata={
            "target_user_id": str(member.user_id),
            "previous_role": previous_role,
            "new_role": new_role.value,
        },
    )
    db.commit()

    return MemberResponse(
        id=member.id,
        organization_id=member.organization_id,
        user_id=member.user_id,
        full_name=user.full_name,
        email=user.email,
        role=member.role,
        status=member.status,
        joined_at=member.joined_at,
    )


def remove_member(
    db: Session,
    *,
    tenant: TenantContext,
    member_id: uuid.UUID,
) -> None:
    """Remove an organization member and immediately invalidate their access."""
    member = db.execute(
        select(OrganizationMember).where(
            OrganizationMember.id == member_id,
            OrganizationMember.organization_id == tenant.organization_id,
            OrganizationMember.status == MembershipStatus.ACTIVE.value,
        )
    ).scalar_one_or_none()
    if member is None:
        raise NotFoundException("Member not found in this organization.")

    target_role = OrganizationRole(member.role)
    if target_role == OrganizationRole.OWNER:
        raise ForbiddenException(
            "The organization owner cannot be removed. Transfer ownership first.",
            code="cannot_remove_owner",
        )

    if not can_manage_target_member(tenant.role, target_role):
        raise ForbiddenException(
            "You do not have permission to remove this member.",
            code="member_removal_forbidden",
        )

    member.status = MembershipStatus.REMOVED.value
    member.updated_at = datetime.now(UTC)

    record_audit_event(
        db,
        action="member.removed",
        resource_type="organization_member",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=member.id,
        metadata={"target_user_id": str(member.user_id), "removed_role": target_role.value},
    )
    db.commit()
