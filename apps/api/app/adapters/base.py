"""Base Source Adapter contract and SSRF-hardened conditional HTTP fetcher (M04.03, M04.13-14)."""

from __future__ import annotations

import hashlib
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from app.core.config import Settings
from app.schemas.data_collection import AdapterObservationOutput, AdapterResource
from app.services.website_retrieval_service import WebsiteRetrievalError, validate_url_for_ssrf

logger = logging.getLogger(__name__)

_DOMAIN_LAST_REQUEST_TS: dict[str, float] = {}


@dataclass
class FetchedResource:
    final_url: str
    http_status: int
    content_type: str
    body: str
    etag: str | None = None
    last_modified: str | None = None
    not_modified: bool = False


def compute_content_hash(normalized_text: str) -> str:
    """Deterministic SHA-256 content hash over whitespace-normalized text (no volatile timestamps)."""
    collapsed = " ".join(normalized_text.split()).strip()
    return hashlib.sha256(collapsed.encode("utf-8")).hexdigest()


def _respect_domain_rate_limit(domain: str, min_interval_seconds: float) -> None:
    if min_interval_seconds <= 0:
        return
    last_ts = _DOMAIN_LAST_REQUEST_TS.get(domain, 0.0)
    now = time.monotonic()
    elapsed = now - last_ts
    if elapsed < min_interval_seconds:
        time.sleep(min(min_interval_seconds - elapsed, 5.0))
    _DOMAIN_LAST_REQUEST_TS[domain] = time.monotonic()


def fetch_authorized_resource(
    url: str,
    settings: Settings,
    *,
    http_client: httpx.Client | None = None,
    etag: str | None = None,
    last_modified: str | None = None,
    max_redirects: int = 3,
    allowed_content_types: tuple[str, ...] = (
        "text/html",
        "application/xhtml",
        "text/plain",
        "application/xml",
        "text/xml",
        "application/json",
    ),
    skip_ssrf_dns: bool = False,
) -> FetchedResource:
    """SSRF-hardened conditional HTTP GET with per-hop redirect validation and size limits."""
    headers = {
        "User-Agent": "SignalIntelBot/1.0 (+https://signalintel.example/bot; authorized-collection)",
        "Accept": "text/html,application/xhtml+xml,application/xml,text/xml,application/json;q=0.9",
    }
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified

    own_client = http_client is None
    client = http_client or httpx.Client(
        timeout=httpx.Timeout(settings.collection_request_timeout_seconds),
        headers=headers,
        follow_redirects=False,
    )

    current = url
    max_bytes = settings.website_analysis_max_response_bytes

    try:
        for _ in range(max_redirects + 1):
            if skip_ssrf_dns:
                canonical = current
                domain = (urlsplit(current).hostname or "").lower()
            else:
                canonical, _, domain = validate_url_for_ssrf(current)

            _respect_domain_rate_limit(domain, settings.collection_domain_min_interval_seconds)

            with client.stream("GET", canonical, headers=headers, follow_redirects=False) as resp:
                if resp.status_code == 304:
                    return FetchedResource(
                        final_url=canonical,
                        http_status=304,
                        content_type=resp.headers.get("content-type") or "",
                        body="",
                        etag=resp.headers.get("etag") or etag,
                        last_modified=resp.headers.get("last-modified") or last_modified,
                        not_modified=True,
                    )

                if resp.status_code in (301, 302, 303, 307, 308):
                    loc = resp.headers.get("location")
                    if not loc:
                        raise WebsiteRetrievalError(
                            "invalid_redirect", "Redirect missing Location."
                        )
                    current = urljoin(canonical, loc)
                    continue

                if resp.status_code in (401, 403, 429):
                    raise WebsiteRetrievalError(
                        "access_restricted",
                        f"Source returned HTTP {resp.status_code} (access restricted/rate limited).",
                    )
                if resp.status_code >= 400:
                    raise WebsiteRetrievalError(
                        "http_error", f"Source returned HTTP {resp.status_code}."
                    )

                ct = (resp.headers.get("content-type") or "").lower()
                if ct and not any(allowed in ct for allowed in allowed_content_types):
                    raise WebsiteRetrievalError(
                        "unsupported_content_type",
                        f"Unsupported content type: {ct[:80]}",
                    )

                chunks: list[bytes] = []
                total = 0
                for chunk in resp.iter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        raise WebsiteRetrievalError(
                            "response_too_large",
                            "Source response exceeded maximum allowed payload size.",
                        )
                    chunks.append(chunk)

                body = b"".join(chunks).decode(resp.encoding or "utf-8", errors="replace")
                return FetchedResource(
                    final_url=canonical,
                    http_status=resp.status_code,
                    content_type=ct,
                    body=body,
                    etag=resp.headers.get("etag"),
                    last_modified=resp.headers.get("last-modified"),
                    not_modified=False,
                )

        raise WebsiteRetrievalError("too_many_redirects", "Source exceeded maximum redirect hops.")
    finally:
        if own_client:
            client.close()


def check_robots_allowed(
    root_url: str,
    target_url: str,
    settings: Settings,
    *,
    http_client: httpx.Client | None = None,
    skip_ssrf_dns: bool = False,
) -> bool:
    """Politely check robots.txt for SignalIntelBot before collecting."""
    parsed = urlsplit(root_url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        res = fetch_authorized_resource(
            robots_url,
            settings,
            http_client=http_client,
            max_redirects=2,
            skip_ssrf_dns=skip_ssrf_dns,
        )
        rp = RobotFileParser()
        rp.parse(res.body.splitlines())
        return rp.can_fetch("SignalIntelBot", target_url)
    except WebsiteRetrievalError:
        return True


class BaseSourceAdapter(ABC):
    """Abstract contract for all SignalIntel data collection source adapters (M04.03)."""

    adapter_name: str = "base_adapter"

    @abstractmethod
    def validate_source(self, source_url: str) -> tuple[str, str]:
        """Validate source URL format & SSRF safety; return (canonical_url, domain)."""

    @abstractmethod
    def discover_resources(
        self,
        source_url: str,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
        max_pages: int = 10,
        skip_ssrf_dns: bool = False,
    ) -> list[AdapterResource]:
        """Discover bounded authorized URLs to collect from the source."""

    def fetch_resource(
        self,
        resource: AdapterResource,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
        etag: str | None = None,
        last_modified: str | None = None,
        skip_ssrf_dns: bool = False,
    ) -> FetchedResource:
        return fetch_authorized_resource(
            resource.url,
            settings,
            http_client=http_client,
            etag=etag,
            last_modified=last_modified,
            skip_ssrf_dns=skip_ssrf_dns,
        )

    @abstractmethod
    def extract_content(
        self, resource: AdapterResource, fetched: FetchedResource
    ) -> AdapterObservationOutput:
        """Extract normalized observations, products/services, and content hash."""

    def extract_metadata(self, fetched: FetchedResource) -> dict[str, Any]:
        return {
            "final_url": fetched.final_url,
            "http_status": fetched.http_status,
            "content_type": fetched.content_type,
            "etag": fetched.etag,
            "last_modified": fetched.last_modified,
            "adapter_name": self.adapter_name,
        }

    def return_source_evidence(self, observation: AdapterObservationOutput) -> dict[str, Any]:
        return {
            "resource_url": observation.resource_url,
            "retrieved_at": observation.retrieved_at.isoformat(),
            "http_status": observation.http_status,
            "content_hash": observation.content_hash,
            "adapter_name": observation.adapter_name,
        }
