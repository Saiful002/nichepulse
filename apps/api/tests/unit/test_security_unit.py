"""M02.41 — Unit tests for password security, JWT, tokens, RBAC, slugs, and audit sanitization."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import Settings
from app.core.constants import OrganizationRole
from app.core.exceptions import BadRequestException, UnauthorizedException
from app.core.permissions import (
    Permission,
    can_assign_role,
    can_manage_target_member,
    get_permissions_for_role,
    has_permission,
)
from app.core.security import (
    generate_opaque_token,
    generate_workspace_slug,
    hash_password,
    hash_token,
    normalize_email,
    sanitize_audit_metadata,
    validate_password_policy,
    verify_password,
)
from app.services.token_service import create_access_token, decode_access_token


def test_argon2id_password_hashing_and_long_passwords() -> None:
    """Argon2id hashes and verifies 15+ and 72+ character passwords without truncation."""
    long_pw_a = "A" * 70 + "unique-suffix-one-987!"
    long_pw_b = "A" * 70 + "unique-suffix-two-123!"
    hashed = hash_password(long_pw_a)

    assert hashed.startswith("$argon2id$")
    assert verify_password(long_pw_a, hashed) is True
    assert verify_password(long_pw_b, hashed) is False


def test_password_policy_enforcement() -> None:
    """Rejects weak/common/email-containing passwords; accepts strong passphrases."""
    validate_password_policy("Solaris-Velvet-Skincare-2026!", email="founder@glowlab.com")

    with pytest.raises(BadRequestException):
        validate_password_policy("short1234")  # < 15 chars

    with pytest.raises(BadRequestException):
        validate_password_policy("password12345678")  # common

    with pytest.raises(BadRequestException):
        validate_password_policy("aaaaaaaaaaaaaaaaa")  # repeated

    with pytest.raises(BadRequestException):
        validate_password_policy("my-founder-secret-999!", email="founder@glowlab.com")


def test_email_normalization() -> None:
    assert normalize_email("  Alice.Smith@Example.COM ") == "alice.smith@example.com"


def test_jwt_lifecycle_and_strict_validation(test_settings: Settings) -> None:
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    token = create_access_token(user_id=user_id, session_id=session_id, settings=test_settings)
    payload = decode_access_token(token, test_settings)

    assert payload["sub"] == str(user_id)
    assert payload["sid"] == str(session_id)
    assert payload["iss"] == test_settings.jwt_issuer
    assert payload["aud"] == test_settings.jwt_audience

    # Tampered signature rejected
    tampered = token[:-4] + "xxxx"
    with pytest.raises(UnauthorizedException):
        decode_access_token(tampered, test_settings)

    # Expired token rejected
    expired_payload = {
        **payload,
        "exp": int((datetime.now(UTC) - timedelta(minutes=5)).timestamp()),
    }
    expired_token = jwt.encode(
        expired_payload, test_settings.jwt_secret_key, algorithm=test_settings.jwt_algorithm
    )
    with pytest.raises(UnauthorizedException):
        decode_access_token(expired_token, test_settings)

    # Unexpected algorithm rejected
    wrong_alg_token = jwt.encode(payload, test_settings.jwt_secret_key, algorithm="HS384")
    with pytest.raises(UnauthorizedException):
        decode_access_token(wrong_alg_token, test_settings)


def test_opaque_token_generation_and_hashing() -> None:
    t1 = generate_opaque_token(32)
    t2 = generate_opaque_token(32)
    assert t1 != t2
    assert len(hash_token(t1)) == 64
    assert hash_token(t1) != t1


def test_rbac_permission_matrix_and_anti_escalation() -> None:
    assert has_permission(OrganizationRole.OWNER, Permission.ORGANIZATION_TRANSFER_OWNERSHIP)
    assert not has_permission(OrganizationRole.ADMIN, Permission.ORGANIZATION_TRANSFER_OWNERSHIP)
    assert not has_permission(OrganizationRole.MEMBER, Permission.ORGANIZATION_UPDATE)
    assert get_permissions_for_role("unknown_role") == frozenset()

    assert can_assign_role(OrganizationRole.OWNER, OrganizationRole.ADMIN)
    assert not can_assign_role(OrganizationRole.OWNER, OrganizationRole.OWNER)
    assert not can_assign_role(OrganizationRole.ADMIN, OrganizationRole.ADMIN)
    assert can_assign_role(OrganizationRole.ADMIN, OrganizationRole.REVIEWER)

    assert not can_manage_target_member(OrganizationRole.ADMIN, OrganizationRole.OWNER)
    assert not can_manage_target_member(OrganizationRole.ADMIN, OrganizationRole.ADMIN)
    assert can_manage_target_member(OrganizationRole.ADMIN, OrganizationRole.MEMBER)


def test_workspace_slug_generation_unicode() -> None:
    assert generate_workspace_slug("GlowLab Skincare Co.") == "glowlab-skincare-co"
    assert generate_workspace_slug("Crème & Beauté Café") == "creme-beaute-cafe"
    unicode_only = generate_workspace_slug("স্কিনকেয়ার")
    assert unicode_only.startswith("workspace-")


def test_audit_metadata_sanitization() -> None:
    cleaned = sanitize_audit_metadata(
        {
            "action_detail": "login",
            "password": "my-secret-password",
            "nested": {"refresh_token": "raw-token", "safe_key": "ok"},
        }
    )
    assert cleaned["action_detail"] == "login"
    assert cleaned["password"] == "[REDACTED]"
    assert cleaned["nested"]["refresh_token"] == "[REDACTED]"
    assert cleaned["nested"]["safe_key"] == "ok"
