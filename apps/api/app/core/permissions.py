"""Centralized RBAC workspace and platform-admin permission definitions."""

from enum import StrEnum

from app.core.constants import OrganizationRole, PlatformRole


class Permission(StrEnum):
    # Milestone 02 — Organization & Team
    ORGANIZATION_READ = "organization.read"
    ORGANIZATION_UPDATE = "organization.update"
    ORGANIZATION_TRANSFER_OWNERSHIP = "organization.transfer_ownership"
    MEMBERS_READ = "members.read"
    MEMBERS_INVITE = "members.invite"
    MEMBERS_UPDATE_ROLE = "members.update_role"
    MEMBERS_REMOVE = "members.remove"
    INVITATIONS_REVOKE = "invitations.revoke"

    # Milestone 03 — Business Configuration
    BUSINESS_PROFILE_READ = "business_profile.read"
    BUSINESS_PROFILE_UPDATE = "business_profile.update"
    ORGANIZATION_BRANDS_READ = "organization_brands.read"
    ORGANIZATION_BRANDS_MANAGE = "organization_brands.manage"
    MARKETS_READ = "markets.read"
    MARKETS_MANAGE = "markets.manage"
    COMPETITORS_READ = "competitors.read"
    COMPETITORS_CREATE = "competitors.create"
    COMPETITORS_UPDATE = "competitors.update"
    COMPETITORS_ARCHIVE = "competitors.archive"
    SOURCES_READ = "sources.read"
    SOURCES_CONFIGURE = "sources.configure"
    SOURCES_REQUEST = "sources.request"
    MONITORING_READ = "monitoring.read"
    MONITORING_UPDATE = "monitoring.update"
    ONBOARDING_READ = "onboarding.read"
    ONBOARDING_MANAGE = "onboarding.manage"

    # Reserved for Milestone 04–07
    INTELLIGENCE_READ = "intelligence.read"
    INTELLIGENCE_REVIEW = "intelligence.review"
    REPORTS_READ = "reports.read"
    REPORTS_MANAGE = "reports.manage"
    BILLING_READ = "billing.read"
    BILLING_MANAGE = "billing.manage"


class PlatformPermission(StrEnum):
    """Global platform-administration permissions (never inherited from workspace roles)."""

    INDUSTRIES_MANAGE = "industries.manage"
    GLOBAL_BRANDS_MANAGE = "global_brands.manage"
    GLOBAL_SOURCES_MANAGE = "global_sources.manage"
    SOURCE_POLICIES_REVIEW = "source_policies.review"
    REVIEW_REQUESTS_MANAGE = "review_requests.manage"
    BILLING_VIEW = "platform.billing.view"
    BILLING_MANAGE = "platform.billing.manage"
    PLANS_MANAGE = "platform.plans.manage"
    FINANCE_MANAGE = "platform.finance.manage"


_READ_ONLY_WORKSPACE_PERMISSIONS: frozenset[Permission] = frozenset(
    {
        Permission.ORGANIZATION_READ,
        Permission.MEMBERS_READ,
        Permission.BUSINESS_PROFILE_READ,
        Permission.ORGANIZATION_BRANDS_READ,
        Permission.MARKETS_READ,
        Permission.COMPETITORS_READ,
        Permission.SOURCES_READ,
        Permission.MONITORING_READ,
        Permission.ONBOARDING_READ,
        Permission.INTELLIGENCE_READ,
        Permission.REPORTS_READ,
        Permission.BILLING_READ,
    }
)

_ADMIN_WORKSPACE_PERMISSIONS: frozenset[Permission] = _READ_ONLY_WORKSPACE_PERMISSIONS | frozenset(
    {
        Permission.ORGANIZATION_UPDATE,
        Permission.MEMBERS_INVITE,
        Permission.MEMBERS_UPDATE_ROLE,
        Permission.MEMBERS_REMOVE,
        Permission.INVITATIONS_REVOKE,
        Permission.BUSINESS_PROFILE_UPDATE,
        Permission.ORGANIZATION_BRANDS_MANAGE,
        Permission.MARKETS_MANAGE,
        Permission.COMPETITORS_CREATE,
        Permission.COMPETITORS_UPDATE,
        Permission.COMPETITORS_ARCHIVE,
        Permission.SOURCES_CONFIGURE,
        Permission.SOURCES_REQUEST,
        Permission.MONITORING_UPDATE,
        Permission.ONBOARDING_MANAGE,
        Permission.INTELLIGENCE_REVIEW,
        Permission.REPORTS_MANAGE,
    }
)

ROLE_PERMISSIONS: dict[OrganizationRole, frozenset[Permission]] = {
    OrganizationRole.OWNER: frozenset(Permission),
    OrganizationRole.ADMIN: _ADMIN_WORKSPACE_PERMISSIONS,
    OrganizationRole.REVIEWER: _READ_ONLY_WORKSPACE_PERMISSIONS
    | frozenset({Permission.INTELLIGENCE_REVIEW, Permission.REPORTS_MANAGE}),
    OrganizationRole.MEMBER: _READ_ONLY_WORKSPACE_PERMISSIONS,
}

PLATFORM_ROLE_PERMISSIONS: dict[PlatformRole, frozenset[PlatformPermission]] = {
    PlatformRole.SUPER_ADMIN: frozenset(PlatformPermission),
    PlatformRole.USER: frozenset(),
}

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


def has_platform_permission(
    platform_role: PlatformRole | str, permission: PlatformPermission
) -> bool:
    """Return True only when the user's platform role explicitly includes the permission."""
    try:
        resolved = (
            platform_role
            if isinstance(platform_role, PlatformRole)
            else PlatformRole(platform_role)
        )
    except ValueError:
        return False
    return permission in PLATFORM_ROLE_PERMISSIONS.get(resolved, frozenset())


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
