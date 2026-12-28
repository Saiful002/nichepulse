"""SSRF-hardened bounded public website retrieval & HTML extraction service (M03E.12-14)."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import logging
import socket
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from app.core.config import Settings
from app.core.exceptions import BadRequestException
from app.utils.url_normalization import normalize_website_url

logger = logging.getLogger(__name__)

ALLOWED_PORTS = frozenset({80, 443})
PRIORITY_PATH_KEYWORDS = (
    "about",
    "story",
    "product",
    "shop",
    "collection",
    "catalog",
    "pricing",
    "price",
    "service",
    "contact",
    "faq",
    "shipping",
)
CLOUD_METADATA_HOSTS = frozenset(
    {
        "169.254.169.254",
        "metadata.google.internal",
        "metadata.goog",
        "100.100.100.200",
    }
)


class WebsiteRetrievalError(Exception):
    """Safe error raised when a website cannot be retrieved or violates SSRF/policy checks."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class ExtractedPage:
    url: str
    title: str
    meta_description: str
    headings: list[str] = field(default_factory=list)
    text_excerpt: str = ""
    structured_data: list[dict] = field(default_factory=list)


@dataclass
class WebsiteExtractionBundle:
    website_url: str
    normalized_domain: str
    pages: list[ExtractedPage] = field(default_factory=list)
    content_hash: str = ""
    robots_checked: bool = False
    robots_allowed: bool = True
    limitations: list[str] = field(default_factory=list)


def _is_unsafe_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_url_for_ssrf(url: str) -> tuple[str, str, str]:
    """Validate URL scheme, port, host, and DNS resolution against SSRF targets (M03E.13)."""
    try:
        canonical, normalized, domain = normalize_website_url(url)
    except BadRequestException as exc:
        raise WebsiteRetrievalError("unsafe_or_invalid_url", exc.message) from exc

    parsed = urlsplit(canonical)
    if parsed.scheme not in ("http", "https"):
        raise WebsiteRetrievalError("unsupported_scheme", "Only HTTP and HTTPS URLs are allowed.")
    if parsed.username or parsed.password:
        raise WebsiteRetrievalError("embedded_credentials", "Embedded URL credentials are blocked.")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if port not in ALLOWED_PORTS:
        raise WebsiteRetrievalError(
            "disallowed_port", "Only standard ports 80 and 443 are allowed."
        )

    host = (parsed.hostname or "").lower().rstrip(".")
    if not host or host in CLOUD_METADATA_HOSTS or host.endswith(".internal"):
        raise WebsiteRetrievalError("blocked_host", "Target host is not permitted.")

    try:
        addr_info = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise WebsiteRetrievalError(
            "dns_resolution_failed", "Could not resolve website domain."
        ) from exc

    if not addr_info:
        raise WebsiteRetrievalError("dns_resolution_failed", "No DNS addresses resolved.")

    for entry in addr_info:
        sockaddr = entry[4]
        ip_str = sockaddr[0]
        if _is_unsafe_ip(ip_str):
            raise WebsiteRetrievalError(
                "ssrf_blocked_ip",
                "Destination resolves to a private, loopback, or restricted IP address.",
            )

    return canonical, normalized, domain


def extract_clean_page_content(url: str, html: str) -> ExtractedPage:
    """Strip noise (nav, footer, scripts, cookie banners) and extract structured business signals."""
    soup = BeautifulSoup(html, "html.parser")

    # Extract JSON-LD structured data before removing script tags
    structured_data: list[dict] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw_ld = script.string or script.get_text() or ""
        if raw_ld.strip():
            try:
                parsed_ld = json.loads(raw_ld)
                if isinstance(parsed_ld, dict):
                    structured_data.append(parsed_ld)
                elif isinstance(parsed_ld, list):
                    structured_data.extend([x for x in parsed_ld if isinstance(x, dict)][:3])
            except json.JSONDecodeError:
                pass
        if len(structured_data) >= 5:
            break

    # Remove non-content / noise tags
    for tag in soup(["script", "style", "noscript", "svg", "iframe", "nav", "footer", "aside"]):
        tag.decompose()

    # Remove obvious cookie banners or hidden nodes
    for el in soup.find_all(attrs={"aria-hidden": "true"}):
        el.decompose()

    title = (soup.title.string.strip() if soup.title and soup.title.string else "")[:200]
    meta_desc_tag = soup.find("meta", attrs={"name": "description"}) or soup.find(
        "meta", attrs={"property": "og:description"}
    )
    meta_desc = ""
    if meta_desc_tag and meta_desc_tag.get("content"):
        meta_desc = str(meta_desc_tag.get("content")).strip()[:400]

    headings: list[str] = []
    for h in soup.find_all(["h1", "h2", "h3"]):
        txt = " ".join(h.get_text(" ", strip=True).split())
        if txt and txt not in headings:
            headings.append(txt[:160])
        if len(headings) >= 15:
            break

    # Extract deduplicated visible text lines
    seen_lines: set[str] = set()
    clean_lines: list[str] = []
    for raw_line in soup.get_text("\n", strip=True).splitlines():
        line = " ".join(raw_line.split())
        if len(line) < 3:
            continue
        low = line.lower()
        if low in seen_lines:
            continue
        if any(k in low for k in ("accept cookies", "cookie policy", "manage preferences")):
            continue
        seen_lines.add(low)
        clean_lines.append(line)

    excerpt = "\n".join(clean_lines)[:3500]
    return ExtractedPage(
        url=url,
        title=title,
        meta_description=meta_desc,
        headings=headings,
        text_excerpt=excerpt,
        structured_data=structured_data[:3],
    )


def _discover_same_site_links(
    base_url: str, base_domain: str, html: str, max_links: int
) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    scored: list[tuple[int, str]] = []
    seen: set[str] = {base_url.rstrip("/")}

    for a in soup.find_all("a", href=True):
        href = str(a["href"]).strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        joined = urljoin(base_url, href)
        try:
            canonical, _, dom = normalize_website_url(joined)
        except BadRequestException:
            continue
        if dom != base_domain:
            continue
        key = canonical.rstrip("/")
        if key in seen:
            continue
        seen.add(key)

        path_low = urlsplit(canonical).path.lower()
        score = sum(2 for kw in PRIORITY_PATH_KEYWORDS if kw in path_low)
        if score > 0:
            scored.append((score, canonical))

    scored.sort(key=lambda item: (-item[0], item[1]))
    return [url for _, url in scored[:max_links]]


def _fetch_safe_url(
    client: httpx.Client,
    url: str,
    *,
    max_redirects: int = 3,
    max_bytes: int = 2097152,
) -> tuple[str, str, str]:
    """Fetch a single URL validating SSRF at every redirect hop and enforcing size/content-type."""
    current = url
    for _ in range(max_redirects + 1):
        canonical, _, _ = validate_url_for_ssrf(current)
        with client.stream("GET", canonical, follow_redirects=False) as resp:
            if resp.status_code in (301, 302, 303, 307, 308):
                loc = resp.headers.get("location")
                if not loc:
                    raise WebsiteRetrievalError("invalid_redirect", "Redirect missing Location.")
                current = urljoin(canonical, loc)
                continue

            if resp.status_code in (401, 403, 429):
                raise WebsiteRetrievalError(
                    "access_restricted",
                    f"Website returned HTTP {resp.status_code} (access restricted).",
                )
            if resp.status_code >= 400:
                raise WebsiteRetrievalError(
                    "http_error",
                    f"Website returned HTTP {resp.status_code}.",
                )

            content_type = (resp.headers.get("content-type") or "").lower()
            if not any(
                ct in content_type for ct in ("text/html", "text/plain", "application/xhtml")
            ):
                raise WebsiteRetrievalError(
                    "unsupported_content_type",
                    f"Unsupported response content type: {content_type[:60]}",
                )

            chunks: list[bytes] = []
            total = 0
            for chunk in resp.iter_bytes():
                total += len(chunk)
                if total > max_bytes:
                    raise WebsiteRetrievalError(
                        "response_too_large",
                        "Website response exceeded the maximum allowed size.",
                    )
                chunks.append(chunk)
            body = b"".join(chunks).decode(resp.encoding or "utf-8", errors="replace")
            return canonical, content_type, body

    raise WebsiteRetrievalError("too_many_redirects", "Website exceeded maximum redirect hops.")


def retrieve_business_website(
    website_url: str,
    settings: Settings,
    *,
    http_client: httpx.Client | None = None,
) -> WebsiteExtractionBundle:
    """Bounded, SSRF-safe, robots-respecting public website retrieval for business analysis."""
    canonical_root, _, domain = validate_url_for_ssrf(website_url)
    bundle = WebsiteExtractionBundle(website_url=canonical_root, normalized_domain=domain)

    headers = {
        "User-Agent": "SignalIntelBot/1.0 (+https://signalintel.example/bot; business-analysis)",
        "Accept": "text/html,application/xhtml+xml,text/plain;q=0.8",
    }
    own_client = http_client is None
    client = http_client or httpx.Client(
        timeout=httpx.Timeout(settings.website_analysis_page_timeout_seconds),
        headers=headers,
        follow_redirects=False,
    )

    try:
        # 1. Check robots.txt politely
        rp = RobotFileParser()
        robots_url = (
            f"{urlsplit(canonical_root).scheme}://{urlsplit(canonical_root).netloc}/robots.txt"
        )
        try:
            _, _, robots_txt = _fetch_safe_url(
                client,
                robots_url,
                max_redirects=2,
                max_bytes=262144,
            )
            rp.parse(robots_txt.splitlines())
            bundle.robots_checked = True
            if not rp.can_fetch("SignalIntelBot", canonical_root):
                bundle.robots_allowed = False
                bundle.limitations.append(
                    "Direct retrieval disallowed by robots.txt; falling back to configured profile."
                )
                return bundle
        except WebsiteRetrievalError:
            bundle.robots_checked = False

        # 2. Fetch homepage
        try:
            final_url, _, home_html = _fetch_safe_url(
                client,
                canonical_root,
                max_redirects=3,
                max_bytes=settings.website_analysis_max_response_bytes,
            )
        except WebsiteRetrievalError as exc:
            bundle.limitations.append(f"Homepage retrieval unavailable: {exc.message}")
            return bundle

        bundle.pages.append(extract_clean_page_content(final_url, home_html))

        # 3. Fetch prioritized same-site pages (up to max_pages - 1)
        max_subpages = max(0, settings.website_analysis_max_pages - 1)
        candidate_links = _discover_same_site_links(final_url, domain, home_html, max_subpages)
        for link in candidate_links:
            if bundle.robots_checked and not rp.can_fetch("SignalIntelBot", link):
                continue
            try:
                page_url, _, page_html = _fetch_safe_url(
                    client,
                    link,
                    max_redirects=3,
                    max_bytes=settings.website_analysis_max_response_bytes,
                )
                bundle.pages.append(extract_clean_page_content(page_url, page_html))
            except WebsiteRetrievalError:
                continue

        hasher = hashlib.sha256()
        for p in bundle.pages:
            hasher.update(p.url.encode("utf-8"))
            hasher.update(p.title.encode("utf-8"))
            hasher.update(p.text_excerpt.encode("utf-8"))
        bundle.content_hash = hasher.hexdigest()
        return bundle
    finally:
        if own_client:
            client.close()
