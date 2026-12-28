"""Domain constants, enums, and HTTP/cookie identifiers."""

from enum import StrEnum


class PlatformRole(StrEnum):
    USER = "user"
    SUPER_ADMIN = "super_admin"


class OrganizationRole(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    REVIEWER = "reviewer"
    MEMBER = "member"


class OrganizationStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"


class MembershipStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    REMOVED = "removed"


class InvitationStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REVOKED = "revoked"
    EXPIRED = "expired"


ACCESS_COOKIE_NAME = "np_access_token"
REFRESH_COOKIE_NAME = "np_refresh_token"
CSRF_COOKIE_NAME = "np_csrf_token"

CSRF_HEADER_NAME = "X-CSRF-Token"
ORG_ID_HEADER_NAME = "X-Organization-ID"

INVITABLE_ROLES: frozenset[OrganizationRole] = frozenset(
    {
        OrganizationRole.ADMIN,
        OrganizationRole.REVIEWER,
        OrganizationRole.MEMBER,
    }
)

SENSITIVE_LOG_KEYS: frozenset[str] = frozenset(
    {
        "password",
        "password_hash",
        "current_password",
        "new_password",
        "token",
        "access_token",
        "refresh_token",
        "token_hash",
        "refresh_token_hash",
        "authorization",
        "cookie",
        "secret",
        "jwt_secret_key",
        "api_key",
    }
)
