"""Organization invitation creation, listing, revocation, and atomic acceptance service."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext
from app.api.dependencies.tenant import TenantContext, resolve_tenant_for_org
from app.core.config import Settings
from app.core.constants import InvitationStatus, MembershipStatus, OrganizationRole
from app.core.exceptions import (
    BadRequestException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
)
from app.core.permissions import can_assign_role
from app.core.security import generate_opaque_token, hash_token, normalize_email
from app.db.tenant_context import set_tenant_context
from app.models.invitation import OrganizationInvitation
from app.models.membership import OrganizationMember
from app.models.organization import Organization
from app.models.user import User
from app.schemas.invitation import InvitationResponse
from app.schemas.organization import OrganizationResponse
from app.services.audit_service import record_audit_event
from app.services.email_service import get_email_service
from app.services.organization_service import get_organization_detail


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _is_postgresql(db: Session) -> bool:
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "postgresql"


def create_invitation(
    db: Session,
    *,
    tenant: TenantContext,
    email: str,
    role: OrganizationRole,
    settings: Settings,
) -> tuple[InvitationResponse, str]:
    """Create a hashed single-use workspace invitation and send the invite email."""
    if role == OrganizationRole.OWNER:
        raise ForbiddenException(
            "Owner role cannot be assigned via invitations.",
            code="owner_invite_forbidden",
        )
    if not can_assign_role(tenant.role, role):
        raise ForbiddenException(
            f"Your role ({tenant.role.value}) cannot invite members with the {role.value} role.",
            code="role_escalation_forbidden",
        )

    normalized = normalize_email(email)
    now = datetime.now(UTC)

    # Reject inviting an already active member of this organization
    existing_member = db.execute(
        select(OrganizationMember)
        .join(User, User.id == OrganizationMember.user_id)
        .where(
            OrganizationMember.organization_id == tenant.organization_id,
            OrganizationMember.status == MembershipStatus.ACTIVE.value,
            User.normalized_email == normalized,
        )
    ).scalar_one_or_none()
    if existing_member is not None:
        raise ConflictException("This user is already an active member of this workspace.")

    # Expire stale pending invitation if past expires_at, or reject duplicate active invite
    pending_invite = db.execute(
        select(OrganizationInvitation).where(
            OrganizationInvitation.organization_id == tenant.organization_id,
            OrganizationInvitation.normalized_email == normalized,
            OrganizationInvitation.status == InvitationStatus.PENDING.value,
        )
    ).scalar_one_or_none()
    if pending_invite is not None:
        if _ensure_utc(pending_invite.expires_at) <= now:
            pending_invite.status = InvitationStatus.EXPIRED.value
            db.flush()
        else:
            raise ConflictException("An active invitation already exists for this email.")

    org = db.execute(
        select(Organization).where(Organization.id == tenant.organization_id)
    ).scalar_one()

    raw_token = generate_opaque_token(32)
    invitation = OrganizationInvitation(
        organization_id=tenant.organization_id,
        invited_by_user_id=tenant.user.id,
        email=email.strip(),
        normalized_email=normalized,
        role=role.value,
        token_hash=hash_token(raw_token),
        status=InvitationStatus.PENDING.value,
        created_at=now,
        expires_at=now + timedelta(hours=settings.invitation_expire_hours),
    )
    db.add(invitation)
    db.flush()

    record_audit_event(
        db,
        action="member.invited",
        resource_type="organization_invitation",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=invitation.id,
        metadata={"invited_role": role.value},
    )
    db.commit()

    get_email_service(settings).send_invitation_email(
        to_email=invitation.email,
        organization_name=org.name,
        inviter_name=tenant.user.full_name,
        role=role.value,
        token=raw_token,
    )

    return InvitationResponse.model_validate(invitation), raw_token


def list_invitations(db: Session, *, tenant: TenantContext) -> list[InvitationResponse]:
    """List workspace invitations (auto-marking expired pending invitations)."""
    now = datetime.now(UTC)
    invitations = list(
        db.execute(
            select(OrganizationInvitation)
            .where(OrganizationInvitation.organization_id == tenant.organization_id)
            .order_by(OrganizationInvitation.created_at.desc())
        )
        .scalars()
        .all()
    )

    changed = False
    for inv in invitations:
        if inv.status == InvitationStatus.PENDING.value and _ensure_utc(inv.expires_at) <= now:
            inv.status = InvitationStatus.EXPIRED.value
            changed = True
    if changed:
        db.commit()

    return [InvitationResponse.model_validate(inv) for inv in invitations]


def revoke_invitation(db: Session, *, tenant: TenantContext, invitation_id: uuid.UUID) -> None:
    """Revoke a pending workspace invitation."""
    invitation = db.execute(
        select(OrganizationInvitation).where(
            OrganizationInvitation.id == invitation_id,
            OrganizationInvitation.organization_id == tenant.organization_id,
        )
    ).scalar_one_or_none()
    if invitation is None:
        raise NotFoundException("Invitation not found.")

    if invitation.status != InvitationStatus.PENDING.value:
        raise BadRequestException("Only pending invitations can be revoked.")

    invitation.status = InvitationStatus.REVOKED.value
    invitation.revoked_at = datetime.now(UTC)

    record_audit_event(
        db,
        action="invitation.revoked",
        resource_type="organization_invitation",
        actor_user_id=tenant.user.id,
        organization_id=tenant.organization_id,
        resource_id=invitation.id,
    )
    db.commit()


def accept_invitation(
    db: Session,
    *,
    auth: AuthContext,
    raw_token: str,
) -> OrganizationResponse:
    """Atomically accept a single-use invitation for the verified matching email."""
    now = datetime.now(UTC)
    token_digest = hash_token(raw_token)

    # Bootstrap lookup by token_hash before tenant context is known
    if _is_postgresql(db):
        row = db.execute(
            text(
                "SELECT id, organization_id, organization_name, email, normalized_email, "
                "role, status, expires_at "
                "FROM lookup_invitation_by_token_hash(:token_hash)"
            ),
            {"token_hash": token_digest},
        ).first()
        if row is None:
            raise BadRequestException("Invitation is invalid or has expired.")
        inv_id = uuid.UUID(str(row[0]))
        org_id = uuid.UUID(str(row[1]))
        inv_normalized_email = str(row[4])
        inv_status = str(row[6])
        inv_expires_at = _ensure_utc(row[7])
    else:
        inv_obj = db.execute(
            select(OrganizationInvitation).where(OrganizationInvitation.token_hash == token_digest)
        ).scalar_one_or_none()
        if inv_obj is None:
            raise BadRequestException("Invitation is invalid or has expired.")
        inv_id = inv_obj.id
        org_id = inv_obj.organization_id
        inv_normalized_email = inv_obj.normalized_email
        inv_status = inv_obj.status
        inv_expires_at = _ensure_utc(inv_obj.expires_at)

    if inv_status != InvitationStatus.PENDING.value or inv_expires_at <= now:
        raise BadRequestException("Invitation is invalid or has expired.")

    if auth.user.normalized_email != inv_normalized_email:
        raise ForbiddenException(
            "This invitation belongs to a different email address.",
            code="invitation_email_mismatch",
        )

    # Establish transaction-local RLS context for the target organization
    set_tenant_context(db, organization_id=org_id, user_id=auth.user.id)

    inv_stmt = select(OrganizationInvitation).where(OrganizationInvitation.id == inv_id)
    if _is_postgresql(db):
        inv_stmt = inv_stmt.with_for_update()
    invitation = db.execute(inv_stmt).scalar_one_or_none()
    if (
        invitation is None
        or invitation.status != InvitationStatus.PENDING.value
        or _ensure_utc(invitation.expires_at) <= now
    ):
        raise BadRequestException("Invitation is invalid or has expired.")

    existing_member = db.execute(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == org_id,
            OrganizationMember.user_id == auth.user.id,
        )
    ).scalar_one_or_none()

    if existing_member is not None:
        if existing_member.status == MembershipStatus.ACTIVE.value:
            raise ConflictException("You are already a member of this workspace.")
        existing_member.role = invitation.role
        existing_member.status = MembershipStatus.ACTIVE.value
        existing_member.joined_at = now
        existing_member.updated_at = now
    else:
        db.add(
            OrganizationMember(
                organization_id=org_id,
                user_id=auth.user.id,
                role=invitation.role,
                status=MembershipStatus.ACTIVE.value,
                joined_at=now,
                created_at=now,
                updated_at=now,
            )
        )

    invitation.status = InvitationStatus.ACCEPTED.value
    invitation.accepted_at = now

    record_audit_event(
        db,
        action="invitation.accepted",
        resource_type="organization_invitation",
        actor_user_id=auth.user.id,
        organization_id=org_id,
        resource_id=invitation.id,
        metadata={"role": invitation.role},
    )
    db.commit()

    tenant = resolve_tenant_for_org(db=db, auth=auth, organization_id=org_id)
    return get_organization_detail(db, tenant=tenant)
