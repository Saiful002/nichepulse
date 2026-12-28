"""Centralized RBAC permission definitions and role-assignment policy."""

from enum import StrEnum

from app.core.constants import OrganizationRole


class Permission(StrEnum):
    ORGANIZATION_READ = "organization.read"
    ORGANIZATION_UPDATE = "organization.update"
    ORGANIZATION_TRANSFER_OWNERSHIP = "organization.transfer_ownership"
    MEMBERS_READ = "members.read"
    MEMBERS_INVITE = "members.invite"
    MEMBERS_UPDATE_ROLE = "members.update_role"
    MEMBERS_REMOVE = "members.remove"
    INVITATIONS_REVOKE = "invitations.revoke"
    # Reserved for Milestone 03+ business modules
    INTELLIGENCE_READ = "intelligence.read"
    INTELLIGENCE_REVIEW = "intelligence.review"
    REPORTS_READ = "reports.read"
    BILLING_MANAGE = "billing.manage"


ROLE_PERMISSIONS: dict[OrganizationRole, frozenset[Permission]] = {
    OrganizationRole.OWNER: frozenset(Permission),
    OrganizationRole.ADMIN: frozenset(
        {
            Permission.ORGANIZATION_READ,
            Permission.ORGANIZATION_UPDATE,
            Permission.MEMBERS_READ,
            Permission.MEMBERS_INVITE,
            Permission.MEMBERS_UPDATE_ROLE,
            Permission.MEMBERS_REMOVE,
            Permission.INVITATIONS_REVOKE,
            Permission.INTELLIGENCE_READ,
            Permission.INTELLIGENCE_REVIEW,
            Permission.REPORTS_READ,
        }
    ),
    OrganizationRole.REVIEWER: frozenset(
        {
            Permission.ORGANIZATION_READ,
            Permission.MEMBERS_READ,
            Permission.INTELLIGENCE_READ,
            Permission.INTELLIGENCE_REVIEW,
            Permission.REPORTS_READ,
        }
    ),
    OrganizationRole.MEMBER: frozenset(
        {
            Permission.ORGANIZATION_READ,
            Permission.MEMBERS_READ,
            Permission.INTELLIGENCE_READ,
            Permission.REPORTS_READ,
        }
    ),
}

# Roles that an actor role is allowed to invite or assign via membership updates.
# Owner cannot be assigned via invitation or member role update (requires transfer-ownership).
ASSIGNABLE_ROLES_BY_ACTOR: dict[OrganizationRole, frozenset[OrganizationRole]] = {
    OrganizationRole.OWNER: frozenset(
        {
            OrganizationRole.ADMIN,
            OrganizationRole.REVIEWER,
            OrganizationRole.MEMBER,
        }
    ),
    OrganizationRole.ADMIN: frozenset(
        {
            OrganizationRole.REVIEWER,
            OrganizationRole.MEMBER,
        }
    ),
    OrganizationRole.REVIEWER: frozenset(),
    OrganizationRole.MEMBER: frozenset(),
}


def get_permissions_for_role(role: OrganizationRole | str) -> frozenset[Permission]:
    """Return the immutable permission set for an organization role (deny by default)."""
    try:
        resolved = role if isinstance(role, OrganizationRole) else OrganizationRole(role)
    except ValueError:
        return frozenset()
    return ROLE_PERMISSIONS.get(resolved, frozenset())


def has_permission(role: OrganizationRole | str, permission: Permission) -> bool:
    """Return True only when the role explicitly includes the requested permission."""
    return permission in get_permissions_for_role(role)


def can_assign_role(actor_role: OrganizationRole, target_role: OrganizationRole) -> bool:
    """Return True if actor_role is permitted to assign target_role."""
    if target_role == OrganizationRole.OWNER:
        return False
    return target_role in ASSIGNABLE_ROLES_BY_ACTOR.get(actor_role, frozenset())


def can_manage_target_member(
    actor_role: OrganizationRole, target_current_role: OrganizationRole
) -> bool:
    """Prevent modifying/removing owners or peer/higher roles."""
    if target_current_role == OrganizationRole.OWNER:
        return False
    if actor_role == OrganizationRole.OWNER:
        return True
    if actor_role == OrganizationRole.ADMIN:
        return target_current_role in {
            OrganizationRole.REVIEWER,
            OrganizationRole.MEMBER,
        }
    return False
