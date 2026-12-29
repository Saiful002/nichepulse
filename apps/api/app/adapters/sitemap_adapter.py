"""Sitemap Adapter for discovering permitted product/service URLs from sitemap.xml (M04.04B)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit

import httpx

from app.adapters.base import (
    BaseSourceAdapter,
    FetchedResource,
    compute_content_hash,
    fetch_authorized_resource,
)
from app.adapters.structured_data_adapter import StructuredDataAdapter
from app.core.config import Settings
from app.schemas.data_collection import AdapterObservationOutput, AdapterResource
from app.services.website_retrieval_service import WebsiteRetrievalError, validate_url_for_ssrf

_PRODUCT_URL_HINTS = ("/product", "/products/", "/shop/", "/item/", "/p/", "/service", "/services/")


def parse_sitemap_xml(xml_body: str, max_urls: int = 50) -> tuple[list[str], list[str]]:
    """Parse sitemap XML returning (child_sitemap_urls, page_urls)."""
    child_sitemaps: list[str] = []
    page_urls: list[str] = []
    try:
        root = ET.fromstring(xml_body.strip())
    except ET.ParseError:
        return child_sitemaps, page_urls

    tag_low = root.tag.lower()
    if tag_low.endswith("sitemapindex"):
        for sm in root.iter():
            if sm.tag.lower().endswith("loc") and sm.text:
                child_sitemaps.append(sm.text.strip())
                if len(child_sitemaps) >= 5:
                    break
    elif tag_low.endswith("urlset"):
        prioritized: list[str] = []
        fallback: list[str] = []
        seen: set[str] = set()
        for el in root.iter():
            if el.tag.lower().endswith("loc") and el.text:
                loc = el.text.strip()
                if loc in seen or not loc.startswith(("http://", "https://")):
                    continue
                seen.add(loc)
                if any(h in loc.lower() for h in _PRODUCT_URL_HINTS):
                    prioritized.append(loc)
                else:
                    fallback.append(loc)
        page_urls = (prioritized + fallback)[:max_urls]
    return child_sitemaps, page_urls


class SitemapAdapter(BaseSourceAdapter):
    """Discovers public product and service URLs via authorized sitemap.xml / sitemapindex."""

    adapter_name = "sitemap_adapter"

    def validate_source(self, source_url: str) -> tuple[str, str]:
        canonical, _, domain = validate_url_for_ssrf(source_url)
        return canonical, domain

    def discover_resources(
        self,
        source_url: str,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
        max_pages: int = 20,
        skip_ssrf_dns: bool = False,
    ) -> list[AdapterResource]:
        parsed = urlsplit(source_url)
        sitemap_url = (
            source_url
            if source_url.lower().endswith(".xml")
            else urljoin(f"{parsed.scheme}://{parsed.netloc}/", "sitemap.xml")
        )
        discovered: list[AdapterResource] = []
        seen: set[str] = set()

        try:
            sm_res = fetch_authorized_resource(
                sitemap_url,
                settings,
                http_client=http_client,
                skip_ssrf_dns=skip_ssrf_dns,
            )
        except WebsiteRetrievalError:
            return [AdapterResource(url=source_url, resource_type="webpage")]

        children, urls = parse_sitemap_xml(sm_res.body, max_urls=max_pages)
        for u in urls:
            if u not in seen:
                seen.add(u)
                discovered.append(
                    AdapterResource(
                        url=u, resource_type="product_page", discovered_from=sitemap_url
                    )
                )

        for child in children:
            if len(discovered) >= max_pages:
                break
            try:
                child_res = fetch_authorized_resource(
                    child, settings, http_client=http_client, skip_ssrf_dns=skip_ssrf_dns
                )
                _, child_urls = parse_sitemap_xml(
                    child_res.body, max_urls=max(1, max_pages - len(discovered))
                )
                for u in child_urls:
                    if u not in seen and len(discovered) < max_pages:
                        seen.add(u)
                        discovered.append(
                            AdapterResource(
                                url=u, resource_type="product_page", discovered_from=child
                            )
                        )
            except WebsiteRetrievalError:
                continue

        return discovered or [AdapterResource(url=source_url, resource_type="webpage")]

    def extract_content(
        self, resource: AdapterResource, fetched: FetchedResource
    ) -> AdapterObservationOutput:
        obs = StructuredDataAdapter().extract_content(resource, fetched)
        obs.adapter_name = self.adapter_name
        return obs
