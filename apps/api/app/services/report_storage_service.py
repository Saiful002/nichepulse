"""Secure report storage (Local + Vercel Blob) and HMAC-SHA256 expiring download tokens."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol

import httpx

from app.core.config import Settings

_SAFE_KEY_RE = re.compile(r"^[a-zA-Z0-9._/\-]+$")
_ALLOWED_MIME = {
    "pdf": "application/pdf",
    "html": "text/html; charset=utf-8",
    "json": "application/json",
}


def sanitize_filename(name: str, fallback: str = "signalintel-report") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_\-]+", "-", (name or "").strip()).strip("-")
    return (cleaned[:80] or fallback).lower()


def _validate_storage_key(storage_key: str) -> str:
    if not storage_key or ".." in storage_key or storage_key.startswith(("/", "\\")):
        raise ValueError("Invalid storage key.")
    if not _SAFE_KEY_RE.match(storage_key):
        raise ValueError("Storage key contains disallowed characters.")
    return storage_key


class ReportStorageBackend(Protocol):
    def save_bytes(
        self,
        *,
        organization_id: uuid.UUID,
        report_id: uuid.UUID,
        version: int,
        ext: str,
        data: bytes,
    ) -> str: ...

    def read_bytes(self, storage_key: str) -> bytes: ...

    def exists(self, storage_key: str) -> bool: ...

    def delete(self, storage_key: str) -> bool: ...


class LocalReportStorage:
    """Tenant-isolated local filesystem storage backend (for local dev & Docker)."""

    def __init__(self, root_dir: str, *, max_bytes: int = 25 * 1024 * 1024) -> None:
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.max_bytes = max_bytes

    def _resolve_safe(self, storage_key: str) -> Path:
        _validate_storage_key(storage_key)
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
        if clean_ext not in _ALLOWED_MIME:
            raise ValueError("Unsupported report artifact extension.")
        if len(data) > self.max_bytes:
            raise ValueError("Report artifact exceeds maximum allowed size.")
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


class VercelBlobReportStorage:
    """Managed object storage backend using Vercel Blob REST API (private by default, M08.11)."""

    def __init__(
        self,
        *,
        token: str,
        api_base_url: str = "https://blob.vercel-storage.com",
        max_bytes: int = 25 * 1024 * 1024,
        http_client: httpx.Client | None = None,
    ) -> None:
        if not token.strip():
            raise ValueError(
                "OBJECT_STORAGE_TOKEN / BLOB_READ_WRITE_TOKEN is required for Vercel Blob."
            )
        self.token = token.strip()
        self.api_base_url = api_base_url.rstrip("/")
        self.max_bytes = max_bytes
        self._http = http_client

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self.token}"}
        if extra:
            headers.update(extra)
        return headers

    def _request(self, method: str, url: str, **kwargs) -> httpx.Response:
        if self._http is not None:
            return self._http.request(method, url, **kwargs)
        return httpx.request(method, url, timeout=30.0, **kwargs)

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
        if clean_ext not in _ALLOWED_MIME:
            raise ValueError("Unsupported report artifact extension.")
        if len(data) > self.max_bytes:
            raise ValueError("Report artifact exceeds maximum allowed size.")
        pathname = (
            f"reports/org_{organization_id.hex}/report_{report_id.hex}_v{version}.{clean_ext}"
        )
        _validate_storage_key(pathname)
        resp = self._request(
            "PUT",
            f"{self.api_base_url}/{pathname}",
            content=data,
            headers=self._headers(
                {
                    "x-content-type": _ALLOWED_MIME[clean_ext],
                    "x-add-random-suffix": "0",
                    "x-cache-control-max-age": "0",
                }
            ),
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"Vercel Blob upload failed ({resp.status_code}).")
        body = resp.json()
        blob_url = str(body.get("url") or "")
        if not blob_url.startswith("https://"):
            raise RuntimeError("Vercel Blob returned an invalid storage URL.")
        return blob_url

    def read_bytes(self, storage_key: str) -> bytes:
        if not storage_key.startswith("https://"):
            raise ValueError("Invalid Vercel Blob storage reference.")
        resp = self._request("GET", storage_key, headers=self._headers())
        if resp.status_code == 404:
            raise FileNotFoundError("Stored report artifact not found in object storage.")
        if resp.status_code >= 400:
            raise RuntimeError(f"Vercel Blob download failed ({resp.status_code}).")
        return resp.content

    def exists(self, storage_key: str) -> bool:
        if not storage_key.startswith("https://"):
            return False
        resp = self._request("HEAD", storage_key, headers=self._headers())
        return resp.status_code == 200

    def delete(self, storage_key: str) -> bool:
        if not storage_key.startswith("https://"):
            return False
        resp = self._request(
            "POST",
            f"{self.api_base_url}/delete",
            json={"urls": [storage_key]},
            headers=self._headers({"Content-Type": "application/json"}),
        )
        return resp.status_code < 400


def get_report_storage(settings: Settings) -> ReportStorageBackend:
    max_bytes = settings.report_max_pdf_size_mb * 1024 * 1024
    if settings.object_storage_provider == "vercel_blob":
        return VercelBlobReportStorage(
            token=settings.effective_blob_token,
            api_base_url=settings.vercel_blob_api_url,
            max_bytes=max_bytes,
        )
    return LocalReportStorage(settings.report_storage_root, max_bytes=max_bytes)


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
        f"report-download:{b64}".encode(),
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
        f"report-download:{b64}".encode(),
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
