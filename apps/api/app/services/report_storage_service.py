"""Secure report storage abstraction and HMAC-SHA256 expiring download tokens (M06.55-59)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.core.config import Settings

_SAFE_KEY_RE = re.compile(r"^[a-zA-Z0-9._/\-]+$")


def sanitize_filename(name: str, fallback: str = "signalintel-report") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_\-]+", "-", (name or "").strip()).strip("-")
    return (cleaned[:80] or fallback).lower()


class LocalReportStorage:
    """Tenant-isolated local storage backend (pluggable for future S3/GCS object storage)."""

    def __init__(self, root_dir: str) -> None:
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve_safe(self, storage_key: str) -> Path:
        if not storage_key or ".." in storage_key or storage_key.startswith(("/", "\\")):
            raise ValueError("Invalid storage key.")
        if not _SAFE_KEY_RE.match(storage_key):
            raise ValueError("Storage key contains disallowed characters.")
        target = (self.root / storage_key).resolve()
        if not str(target).startswith(str(self.root)):
            raise ValueError("Path traversal blocked.")
        return target

    def save_bytes(
        self,
        *,
        organization_id: uuid.UUID,
        report_id: uuid.UUID,
        version: int,
        ext: str,
        data: bytes,
    ) -> str:
        clean_ext = ext.lstrip(".").lower()
        if clean_ext not in ("pdf", "html", "json"):
            raise ValueError("Unsupported report artifact extension.")
        key = f"org_{organization_id.hex}/report_{report_id.hex}_v{version}.{clean_ext}"
        path = self._resolve_safe(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def read_bytes(self, storage_key: str) -> bytes:
        path = self._resolve_safe(storage_key)
        if not path.exists() or not path.is_file():
            raise FileNotFoundError("Stored report artifact not found.")
        return path.read_bytes()

    def exists(self, storage_key: str) -> bool:
        try:
            path = self._resolve_safe(storage_key)
            return path.exists() and path.is_file()
        except ValueError:
            return False

    def delete(self, storage_key: str) -> bool:
        try:
            path = self._resolve_safe(storage_key)
            if path.exists() and path.is_file():
                path.unlink()
                return True
            return False
        except ValueError:
            return False


def get_report_storage(settings: Settings) -> LocalReportStorage:
    return LocalReportStorage(settings.report_storage_root)


def create_signed_download_token(
    *,
    settings: Settings,
    organization_id: uuid.UUID,
    report_id: uuid.UUID,
    ttl_minutes: int | None = None,
) -> tuple[str, datetime]:
    """Create a short-lived HMAC-SHA256 signed download token bound to org + report."""
    expires_at = datetime.now(UTC) + timedelta(
        minutes=ttl_minutes or settings.report_signed_url_ttl_minutes
    )
    payload = {
        "org_id": str(organization_id),
        "report_id": str(report_id),
        "exp": int(expires_at.timestamp()),
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(
        settings.jwt_secret_key.encode("utf-8"),
        f"report-download:{b64}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{b64}.{sig}", expires_at


def verify_signed_download_token(
    *,
    settings: Settings,
    token: str,
    expected_report_id: uuid.UUID,
    expected_organization_id: uuid.UUID | None = None,
) -> tuple[uuid.UUID, uuid.UUID] | None:
    """Verify signature, expiration, and report/org binding. Returns (org_id, report_id) or None."""
    if not token or "." not in token:
        return None
    parts = token.split(".", 1)
    if len(parts) != 2:
        return None
    b64, sig = parts
    expected_sig = hmac.new(
        settings.jwt_secret_key.encode("utf-8"),
        f"report-download:{b64}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return None
    try:
        padded = b64 + "=" * (-len(b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        exp = int(payload["exp"])
        if datetime.now(UTC).timestamp() > exp:
            return None
        org_id = uuid.UUID(payload["org_id"])
        rep_id = uuid.UUID(payload["report_id"])
    except Exception:
        return None
    if rep_id != expected_report_id:
        return None
    if expected_organization_id is not None and org_id != expected_organization_id:
        return None
    return org_id, rep_id
