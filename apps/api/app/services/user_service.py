"""User profile and RLS-safe membership listing service."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.constants import MembershipStatus, OrganizationStatus
from app.core.permissions import get_permissions_for_role
from app.db.tenant_context import set_tenant_context
from app.models.membership import OrganizationMember
from app.models.organization import Organization
from app.models.user import User
from app.schemas.user import UserMembershipSummary


def list_user_memberships(db: Session, *, user_id: uuid.UUID) -> list[UserMembershipSummary]:
    """Return active organization memberships for the authenticated user."""
    set_tenant_context(db, user_id=user_id)
    bind = db.get_bind()

    if bind is not None and bind.dialect.name == "postgresql":
        rows = db.execute(
            text(
                "SELECT organization_id, name, slug, role, member_status, joined_at "
                "FROM list_user_organizations(:user_id)"
            ),
            {"user_id": str(user_id)},
        ).all()
        return [
            UserMembershipSummary(
                organization_id=uuid.UUID(str(row[0])),
                organization_name=str(row[1]),
                organization_slug=str(row[2]),
                role=str(row[3]),
                permissions=sorted(p.value for p in get_permissions_for_role(str(row[3]))),
                status=str(row[4]),
                joined_at=row[5],
            )
            for row in rows
        ]

    rows = db.execute(
        select(
            Organization.id,
            Organization.name,
            Organization.slug,
            OrganizationMember.role,
            OrganizationMember.status,
            OrganizationMember.joined_at,
        )
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(
            OrganizationMember.user_id == user_id,
            OrganizationMember.status == MembershipStatus.ACTIVE.value,
            Organization.status == OrganizationStatus.ACTIVE.value,
        )
        .order_by(Organization.created_at.asc())
    ).all()

    return [
        UserMembershipSummary(
            organization_id=row[0],
            organization_name=row[1],
            organization_slug=row[2],
            role=row[3],
            permissions=sorted(p.value for p in get_permissions_for_role(row[3])),
            status=row[4],
            joined_at=row[5],
        )
        for row in rows
    ]


def update_user_profile(
    db: Session,
    *,
    user: User,
    full_name: str | None = None,
    avatar_url: str | None = None,
) -> User:
    """Update only permitted user profile fields."""
    if full_name is not None:
        user.full_name = full_name.strip()
    if avatar_url is not None:
        cleaned = avatar_url.strip()
        user.avatar_url = cleaned if cleaned else None
    user.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(user)
    return user
