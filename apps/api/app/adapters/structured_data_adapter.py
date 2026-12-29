"""Structured Data Adapter (JSON-LD Schema.org Product/Offer/Service/Organization + OpenGraph)."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from app.adapters.base import (
    BaseSourceAdapter,
    FetchedResource,
    compute_content_hash,
)
from app.core.config import Settings
from app.schemas.data_collection import (
    AdapterObservationOutput,
    AdapterResource,
    ExtractedProductOrService,
    ExtractedVariantItem,
)
from app.services.website_retrieval_service import extract_clean_page_content, validate_url_for_ssrf

_PRICE_NUM_RE = re.compile(r"([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)")


def parse_decimal_price(value: Any) -> Decimal | None:
    """Safely parse monetary values into Decimal (never float arithmetic)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value.quantize(Decimal("0.01")) if value >= 0 else None
    if isinstance(value, (int, float)):
        try:
            d = Decimal(str(value)).quantize(Decimal("0.01"))
            return d if d >= 0 else None
        except InvalidOperation:
            return None
    raw = str(value).strip()
    if not raw:
        return None
    m = _PRICE_NUM_RE.search(raw)
    if not m:
        return None
    try:
        d = Decimal(m.group(1).replace(",", "")).quantize(Decimal("0.01"))
        return d if d >= 0 else None
    except InvalidOperation:
        return None


def map_schema_availability(raw: Any) -> str:
    if not raw:
        return "unknown"
    low = str(raw).lower()
    if "instock" in low or "in_stock" in low or "available" in low:
        return "in_stock"
    if "outofstock" in low or "out_of_stock" in low or "soldout" in low or "sold out" in low:
        return "out_of_stock"
    if "preorder" in low or "pre-order" in low:
        return "preorder"
    if "discontinued" in low:
        return "discontinued"
    return "unknown"


def _flatten_jsonld_nodes(data: Any) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    if isinstance(data, list):
        for item in data:
            nodes.extend(_flatten_jsonld_nodes(item))
    elif isinstance(data, dict):
        if "@graph" in data and isinstance(data["@graph"], list):
            for g in data["@graph"]:
                nodes.extend(_flatten_jsonld_nodes(g))
        else:
            nodes.append(data)
    return nodes


def extract_structured_entities_from_html(
    page_url: str, html: str
) -> tuple[list[ExtractedProductOrService], dict[str, Any]]:
    """Extract Schema.org Product, Offer, AggregateOffer, Service, and Organization metadata."""
    soup = BeautifulSoup(html, "html.parser")
    entities: list[ExtractedProductOrService] = []
    metadata: dict[str, Any] = {"jsonld_types": [], "breadcrumbs": []}

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text() or ""
        if not raw.strip():
            continue
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            continue

        for node in _flatten_jsonld_nodes(parsed):
            raw_type = node.get("@type")
            types = raw_type if isinstance(raw_type, list) else [raw_type]
            type_names = [str(t) for t in types if t]
            metadata["jsonld_types"].extend(type_names)

            if "BreadcrumbList" in type_names:
                items = node.get("itemListElement") or []
                for it in items:
                    if isinstance(it, dict) and it.get("name"):
                        metadata["breadcrumbs"].append(str(it["name"]))

            if "Product" in type_names or "Service" in type_names:
                is_service = "Service" in type_names and "Product" not in type_names
                name = str(node.get("name") or "").strip()
                if not name:
                    continue
                prod_url = urljoin(page_url, str(node.get("url") or page_url))
                brand_raw = node.get("brand")
                brand_name = (
                    brand_raw.get("name")
                    if isinstance(brand_raw, dict)
                    else (str(brand_raw) if brand_raw else None)
                )
                img_raw = node.get("image")
                image_url = None
                if isinstance(img_raw, str):
                    image_url = urljoin(page_url, img_raw)
                elif isinstance(img_raw, list) and img_raw:
                    first = img_raw[0]
                    image_url = (
                        urljoin(page_url, first)
                        if isinstance(first, str)
                        else (first.get("url") if isinstance(first, dict) else None)
                    )
                elif isinstance(img_raw, dict) and img_raw.get("url"):
                    image_url = urljoin(page_url, str(img_raw["url"]))

                offers = node.get("offers")
                current_price: Decimal | None = None
                original_price: Decimal | None = None
                currency: str | None = None
                availability = "unknown"
                variants: list[ExtractedVariantItem] = []

                offer_list = (
                    offers
                    if isinstance(offers, list)
                    else ([offers] if isinstance(offers, dict) else [])
                )
                for idx, off in enumerate(offer_list):
                    if not isinstance(off, dict):
                        continue
                    off_type = str(off.get("@type") or "")
                    p = (
                        parse_decimal_price(off.get("lowPrice"))
                        if "AggregateOffer" in off_type
                        else parse_decimal_price(off.get("price"))
                    )
                    high_p = (
                        parse_decimal_price(off.get("highPrice"))
                        if "AggregateOffer" in off_type
                        else parse_decimal_price(
                            off.get("highPrice") or off.get("priceBeforeDiscount")
                        )
                    )
                    cur = str(off.get("priceCurrency") or "").strip().upper()[:3] or None
                    avail = map_schema_availability(off.get("availability"))

                    if idx == 0:
                        current_price = p
                        original_price = high_p if (high_p and p and high_p > p) else None
                        currency = cur
                        availability = avail

                    if len(offer_list) > 1 or off.get("sku") or off.get("name"):
                        variants.append(
                            ExtractedVariantItem(
                                external_variant_id=str(off.get("sku") or f"offer_{idx}"),
                                variant_name=str(off.get("name") or f"Variant {idx + 1}")[:200],
                                sku=str(off.get("sku"))[:120] if off.get("sku") else None,
                                current_price=p,
                                currency=cur,
                                availability_status=avail,  # type: ignore[arg-type]
                            )
                        )

                is_on_sale = bool(
                    original_price is not None
                    and current_price is not None
                    and original_price > current_price
                )
                entities.append(
                    ExtractedProductOrService(
                        entity_type="service" if is_service else "product",
                        external_product_id=str(node.get("productID") or node.get("sku") or "")[
                            :160
                        ]
                        or None,
                        product_name=name[:240],
                        product_url=prod_url[:1024],
                        product_category=(
                            str(node.get("category"))[:160] if node.get("category") else None
                        ),
                        brand_name=str(brand_name)[:160] if brand_name else None,
                        description=str(node.get("description") or "").strip()[:4000],
                        sku=str(node.get("sku"))[:120] if node.get("sku") else None,
                        image_url=image_url[:1024] if image_url else None,
                        availability_status=availability,  # type: ignore[arg-type]
                        current_price=current_price,
                        original_price=original_price,
                        currency=currency,
                        is_on_sale=is_on_sale,
                        variants=variants,
                    )
                )

    metadata["jsonld_types"] = sorted(set(metadata["jsonld_types"]))
    return entities, metadata


class StructuredDataAdapter(BaseSourceAdapter):
    """Adapter focused on Schema.org JSON-LD Product, Offer, Service, and Organization extraction."""

    adapter_name = "structured_data_adapter"

    def validate_source(self, source_url: str) -> tuple[str, str]:
        canonical, _, domain = validate_url_for_ssrf(source_url)
        return canonical, domain

    def discover_resources(
        self,
        source_url: str,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
        max_pages: int = 10,
        skip_ssrf_dns: bool = False,
    ) -> list[AdapterResource]:
        return [AdapterResource(url=source_url, resource_type="structured_page")]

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
