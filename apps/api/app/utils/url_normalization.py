"""URL normalization, domain validation, and SSRF-precheck utilities (no outbound requests)."""

import ipaddress
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.core.exceptions import BadRequestException

_ALLOWED_SCHEMES = frozenset({"http", "https"})
_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
        "metadata.google.internal",
        "169.254.169.254",
    }
)
_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".arpa")
_TRACKING_PARAMS = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "fbclid",
        "gclid",
        "mc_cid",
        "mc_eid",
    }
)
_DOMAIN_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")

SHARED_MARKETPLACE_DOMAINS: frozenset[str] = frozenset(
    {
        "amazon.com",
        "amazon.co.uk",
        "amazon.ca",
        "sephora.com",
        "ulta.com",
        "target.com",
        "walmart.com",
        "ebay.com",
        "etsy.com",
        "shopify.com",
        "instagram.com",
        "tiktok.com",
        "facebook.com",
        "youtube.com",
        "linkedin.com",
        "reddit.com",
        "trustpilot.com",
    }
)


def normalize_domain(raw_host: str) -> str:
    """Validate and normalize a hostname (IDNA-safe, lowercase, strips leading www.)."""
    host = raw_host.strip().rstrip(".").lower()
    if not host:
        raise BadRequestException("Website host is empty.")
    if host in _BLOCKED_HOSTNAMES or host.endswith(_BLOCKED_SUFFIXES):
        raise BadRequestException("Local, loopback, or internal hostnames are not permitted.")

    # Reject raw IP addresses (IPv4/IPv6 — private, loopback, link-local, or bare IPs)
    stripped_ip = host.strip("[]")
    try:
        ip_obj = ipaddress.ip_address(stripped_ip)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise BadRequestException("Private, loopback, or reserved IP destinations are blocked.")
        raise BadRequestException("Direct IP addresses are not permitted; provide a domain name.")
    except ValueError:
        pass

    try:
        ascii_host = host.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise BadRequestException(
            "Website hostname contains invalid international characters."
        ) from exc

    if "." not in ascii_host or len(ascii_host) > 253:
        raise BadRequestException("Website must use a valid fully-qualified domain name.")

    labels = ascii_host.split(".")
    if any(not _DOMAIN_LABEL_RE.fullmatch(label) for label in labels):
        raise BadRequestException("Website domain contains invalid characters.")

    return ascii_host[4:] if ascii_host.startswith("www.") and len(labels) > 2 else ascii_host


def normalize_website_url(raw_url: str) -> tuple[str, str, str]:
    """Validate and normalize an HTTP/HTTPS URL without making any network requests.

    Returns (canonical_url, normalized_url, normalized_domain).
    """
    cleaned = raw_url.strip()
    if not cleaned:
        raise BadRequestException("URL cannot be empty.")

    parts = urlsplit(cleaned)
    scheme = parts.scheme.lower()
    if scheme not in _ALLOWED_SCHEMES:
        raise BadRequestException("Only http:// and https:// URLs are supported.")

    if parts.username or parts.password or "@" in parts.netloc:
        raise BadRequestException("Embedded credentials in URLs are not allowed.")

    if not parts.hostname:
        raise BadRequestException("URL must include a valid hostname.")

    domain = normalize_domain(parts.hostname)

    # Reject non-standard ports in local/metadata ranges or invalid ports
    try:
        port = parts.port
    except ValueError as exc:
        raise BadRequestException("URL contains an invalid port.") from exc

    host_ascii = parts.hostname.strip().rstrip(".").lower().encode("idna").decode("ascii")
    netloc = host_ascii
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = f"{host_ascii}:{port}"

    path = parts.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    filtered_query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS
    ]
    filtered_query.sort(key=lambda item: item[0])
    query_str = urlencode(filtered_query)

    canonical_url = urlunsplit((scheme, netloc, path, query_str, ""))
    normalized_url = urlunsplit(("https", domain, path.lower(), query_str, ""))
    return canonical_url, normalized_url, domain


def is_shared_marketplace_domain(domain: str) -> bool:
    """Return True if the domain is a shared marketplace or social platform."""
    d = domain.lower()
    return d in SHARED_MARKETPLACE_DOMAINS or any(
        d.endswith(f".{shared}") for shared in SHARED_MARKETPLACE_DOMAINS
    )
