"""Centralized cryptographic, password policy, token hashing, and sanitization utilities."""

import hashlib
import hmac
import re
import secrets
import unicodedata
from typing import Any

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.constants import SENSITIVE_LOG_KEYS
from app.core.exceptions import BadRequestException

MIN_PASSWORD_LENGTH = 15
MAX_PASSWORD_LENGTH = 256

# Curated lowercase blocklist of commonly breached / weak passwords & passphrases
_COMMON_PASSWORDS: frozenset[str] = frozenset(
    {
        "password1234567",
        "password12345678",
        "123456789012345",
        "1234567890123456",
        "qwertyuiopasdfg",
        "qwertyuiop12345",
        "letmein12345678",
        "welcome12345678",
        "iloveyou1234567",
        "admin1234567890",
        "changeme1234567",
        "correcthorsebatterystaple",
        "signalintel12345",
        "aaaaaaaaaaaaaaaa",
        "000000000000000",
    }
)

_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=2,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)

# Precomputed dummy hash used to equalize login timing for non-existent users
_DUMMY_PASSWORD_HASH: str = _password_hasher.hash("dummy-timing-equalization-secret-0000")


def normalize_email(email: str) -> str:
    """Normalize an email address for case-insensitive uniqueness and lookup."""
    return email.strip().lower()


def validate_password_policy(password: str, email: str | None = None) -> None:
    """Enforce NIST-aligned password policy without silent truncation."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise BadRequestException(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.",
            field_errors=[
                {
                    "field": "password",
                    "message": f"Must be at least {MIN_PASSWORD_LENGTH} characters.",
                }
            ],
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise BadRequestException(
            f"Password must not exceed {MAX_PASSWORD_LENGTH} characters.",
            field_errors=[
                {
                    "field": "password",
                    "message": f"Must be at most {MAX_PASSWORD_LENGTH} characters.",
                }
            ],
        )

    lowered = password.strip().lower()
    if lowered in _COMMON_PASSWORDS or len(set(lowered)) <= 2:
        raise BadRequestException(
            "Password is too common or predictable. Choose a stronger passphrase.",
            field_errors=[
                {
                    "field": "password",
                    "message": "Password is too common or predictable.",
                }
            ],
        )

    if email:
        local_part = normalize_email(email).split("@")[0]
        if len(local_part) >= 5 and local_part in lowered:
            raise BadRequestException(
                "Password should not contain your email address.",
                field_errors=[
                    {
                        "field": "password",
                        "message": "Password should not contain your email address.",
                    }
                ],
            )


def hash_password(password: str) -> str:
    """Hash a plaintext password with Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Return True if stored Argon2id parameters are outdated."""
    try:
        return _password_hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False


def verify_dummy_password(password: str) -> None:
    """Run Argon2id verification against a dummy hash to reduce timing side-channels."""
    verify_password(password, _DUMMY_PASSWORD_HASH)


def generate_opaque_token(num_bytes: int = 32) -> str:
    """Generate a cryptographically secure URL-safe random token."""
    return secrets.token_urlsafe(num_bytes)


def hash_token(token: str) -> str:
    """Hash a high-entropy opaque token using SHA-256 for database storage."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def constant_time_equals(left: str, right: str) -> bool:
    """Compare two strings in constant time."""
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


def generate_workspace_slug(name: str) -> str:
    """Generate a clean, URL-safe slug from a potentially Unicode workspace name."""
    normalized = unicodedata.normalize("NFKD", name)
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_only).strip("-")
    if not slug:
        slug = f"workspace-{secrets.token_hex(4)}"
    return slug[:96]


def sanitize_user_agent(user_agent: str | None) -> str | None:
    """Produce a compact, log-safe user-agent summary."""
    if not user_agent:
        return None
    cleaned = re.sub(r"[\r\n\t\x00-\x1f\x7f]+", " ", user_agent).strip()
    return cleaned[:160] if cleaned else None


def sanitize_audit_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Recursively remove or redact sensitive keys before writing audit records."""
    if not metadata:
        return {}

    sanitized: dict[str, Any] = {}
    for key, value in metadata.items():
        if key.lower() in SENSITIVE_LOG_KEYS:
            sanitized[key] = "[REDACTED]"
        elif isinstance(value, dict):
            sanitized[key] = sanitize_audit_metadata(value)
        elif isinstance(value, list):
            sanitized[key] = [
                sanitize_audit_metadata(item) if isinstance(item, dict) else item for item in value
            ]
        else:
            sanitized[key] = value
    return sanitized
