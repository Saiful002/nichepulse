"""Ecommerce & Website Adapters for authorized product, pricing, discount & service extraction."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from decimal import Decimal
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from app.adapters.base import (
    BaseSourceAdapter,
    FetchedResource,
    compute_content_hash,
    fetch_authorized_resource,
)
from app.adapters.structured_data_adapter import (
    extract_structured_entities_from_html,
    map_schema_availability,
    parse_decimal_price,
)
from app.core.config import Settings
from app.core.exceptions import BadRequestException
from app.schemas.data_collection import (
    AdapterObservationOutput,
    AdapterResource,
    ExtractedProductOrService,
)
from app.services.website_retrieval_service import (
    WebsiteRetrievalError,
    extract_clean_page_content,
    validate_url_for_ssrf,
)
from app.utils.url_normalization import normalize_website_url

_CURRENCY_SYMBOL_MAP = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "¥": "JPY",
    "৳": "BDT",
}
_PRICE_WITH_SYMBOL_RE = re.compile(r"([$€£¥৳])\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)")
_PROMO_RE = re.compile(
    r"(\b\d{1,2}%\s*off\b|\bsave\s*[$€£]?\d+|\bfree\s+shipping\b|\blimited\s+time\s+offer\b|\bsale\b)",
    re.IGNORECASE,
)
_PRODUCT_LINK_KEYWORDS = (
    "/product",
    "/products/",
    "/shop/",
    "/p/",
    "/item/",
    "/service",
    "/pricing",
)


def _detect_heuristic_product_or_service(
    page_url: str, html: str
) -> list[ExtractedProductOrService]:
    """Fallback generic ecommerce/service extractor when JSON-LD is absent (no hardcoded layout)."""
    soup = BeautifulSoup(html, "html.parser")
    og_title = soup.find("meta", attrs={"property": "og:title"})
    h1 = soup.find("h1")
    title = (
        (og_title.get("content") if og_title and og_title.get("content") else None)
        or (h1.get_text(" ", strip=True) if h1 else None)
        or (soup.title.string.strip() if soup.title and soup.title.string else "")
    )
    title = str(title).strip()[:240]
    if not title:
        return []

    og_desc = soup.find("meta", attrs={"property": "og:description"}) or soup.find(
        "meta", attrs={"name": "description"}
    )
    desc = str(og_desc.get("content") or "").strip()[:4000] if og_desc else ""
    og_img = soup.find("meta", attrs={"property": "og:image"})
    img_url = (
        urljoin(page_url, str(og_img.get("content")).strip())
        if og_img and og_img.get("content")
        else None
    )

    # Check OpenGraph / product meta prices first
    meta_price = soup.find("meta", attrs={"property": "product:price:amount"}) or soup.find(
        "meta", attrs={"property": "og:price:amount"}
    )
    meta_curr = soup.find("meta", attrs={"property": "product:price:currency"}) or soup.find(
        "meta", attrs={"property": "og:price:currency"}
    )
    current_price: Decimal | None = (
        parse_decimal_price(meta_price.get("content")) if meta_price else None
    )
    currency: str | None = (
        str(meta_curr.get("content")).strip().upper()[:3]
        if meta_curr and meta_curr.get("content")
        else None
    )

    # Strikethrough original price (<del>, <s>) — remove after extracting so current price skips it
    original_price: Decimal | None = None
    for strike in soup.find_all(["del", "s"]):
        m = _PRICE_WITH_SYMBOL_RE.search(strike.get_text(" ", strip=True))
        if m and original_price is None:
            p = parse_decimal_price(m.group(2))
            if p is not None:
                original_price = p
                if not currency:
                    currency = _CURRENCY_SYMBOL_MAP.get(m.group(1))
        strike.decompose()

    visible_text = soup.get_text(" ", strip=True)
    if current_price is None:
        m = _PRICE_WITH_SYMBOL_RE.search(visible_text)
        if m:
            current_price = parse_decimal_price(m.group(2))
            if not currency:
                currency = _CURRENCY_SYMBOL_MAP.get(m.group(1))

    # Avoid treating strikethrough price as lower than current
    if original_price is not None and current_price is not None and original_price <= current_price:
        original_price = None

    promo_match = _PROMO_RE.search(visible_text)
    promo_text = promo_match.group(0)[:512] if promo_match else None
    is_on_sale = bool(original_price is not None and current_price is not None)

    low_text = visible_text.lower()
    availability = "unknown"
    if "out of stock" in low_text or "sold out" in low_text:
        availability = "out_of_stock"
    elif "add to cart" in low_text or "in stock" in low_text or "buy now" in low_text:
        availability = "in_stock"

    is_service = any(
        kw in urlsplit(page_url).path.lower() for kw in ("/service", "/services", "/consulting")
    )
    if (
        current_price is None
        and not is_service
        and "/product" not in urlsplit(page_url).path.lower()
    ):
        return []

    return [
        ExtractedProductOrService(
            entity_type="service" if is_service else "product",
            product_name=title,
            product_url=page_url[:1024],
            description=desc,
            image_url=img_url[:1024] if img_url else None,
            availability_status=map_schema_availability(availability),  # type: ignore[arg-type]
            current_price=current_price,
            original_price=original_price,
            currency=currency,
            is_on_sale=is_on_sale,
            promo_text=promo_text,
        )
    ]


class EcommerceAdapter(BaseSourceAdapter):
    """Authorized ecommerce catalog/product adapter combining JSON-LD + generic HTML extraction."""

    adapter_name = "ecommerce_adapter"

    def validate_source(self, source_url: str) -> tuple[str, str]:
        canonical, _, domain = validate_url_for_ssrf(source_url)
        return canonical, domain

    def discover_resources(
        self,
        source_url: str,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
        max_pages: int = 15,
        skip_ssrf_dns: bool = False,
    ) -> list[AdapterResource]:
        resources = [AdapterResource(url=source_url, resource_type="catalog_or_product")]
        seen = {source_url.rstrip("/")}
        base_domain = (urlsplit(source_url).hostname or "").lower()

        if max_pages <= 1:
            return resources

        try:
            root = fetch_authorized_resource(
                source_url, settings, http_client=http_client, skip_ssrf_dns=skip_ssrf_dns
            )
        except WebsiteRetrievalError:
            return resources

        soup = BeautifulSoup(root.body, "html.parser")
        for a in soup.find_all("a", href=True):
            if len(resources) >= max_pages:
                break
            href = str(a["href"]).strip()
            if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
                continue
            joined = urljoin(root.final_url, href)
            try:
                canonical, _, dom = normalize_website_url(joined)
            except BadRequestException:
                continue
            if dom != base_domain:
                continue
            key = canonical.rstrip("/")
            if key in seen:
                continue
            if any(kw in urlsplit(canonical).path.lower() for kw in _PRODUCT_LINK_KEYWORDS):
                seen.add(key)
                resources.append(
                    AdapterResource(
                        url=canonical,
                        resource_type="product_page",
                        discovered_from=root.final_url,
                    )
                )
        return resources

    def extract_content(
        self, resource: AdapterResource, fetched: FetchedResource
    ) -> AdapterObservationOutput:
        now = datetime.now(UTC)
        if fetched.not_modified:
            return AdapterObservationOutput(
                resource_url=fetched.final_url,
                resource_type=resource.resource_type,
                adapter_name=self.adapter_name,
                retrieved_at=now,
                http_status=304,
                etag=fetched.etag,
                last_modified=fetched.last_modified,
                not_modified=True,
                content_hash=compute_content_hash("304-not-modified"),
            )

        page = extract_clean_page_content(fetched.final_url, fetched.body)
        entities, sd_meta = extract_structured_entities_from_html(fetched.final_url, fetched.body)
        if not entities:
            entities = _detect_heuristic_product_or_service(fetched.final_url, fetched.body)

        hash_input = f"{page.title}\n{page.meta_description}\n{page.text_excerpt}"
        return AdapterObservationOutput(
            resource_url=fetched.final_url,
            resource_type=resource.resource_type,
            adapter_name=self.adapter_name,
            retrieved_at=now,
            http_status=fetched.http_status,
            content_type=fetched.content_type,
            etag=fetched.etag,
            last_modified=fetched.last_modified,
            page_title=page.title,
            meta_description=page.meta_description,
            headings=page.headings,
            clean_text_excerpt=page.text_excerpt[:2500],
            content_hash=compute_content_hash(hash_input),
            products=entities,
            metadata={**self.extract_metadata(fetched), **sd_meta},
        )


class WebsiteAdapter(EcommerceAdapter):
    """General authorized competitor website adapter (M04.04A)."""

    adapter_name = "website_adapter"
