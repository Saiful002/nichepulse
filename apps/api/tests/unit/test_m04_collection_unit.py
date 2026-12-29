"""Unit tests for SignalIntel Milestone 04 adapters, Decimal price math, hashing & deduplication."""

import uuid
from decimal import Decimal

from app.adapters.base import FetchedResource, compute_content_hash
from app.adapters.ecommerce_adapter import EcommerceAdapter
from app.adapters.sitemap_adapter import parse_sitemap_xml
from app.adapters.structured_data_adapter import (
    extract_structured_entities_from_html,
    parse_decimal_price,
)
from app.schemas.data_collection import AdapterResource
from app.services.change_detection_service import (
    compute_discount_percentage,
    compute_event_fingerprint,
    compute_price_change_metrics,
)


def test_sitemap_xml_parsing_urlset_and_index() -> None:
    urlset_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <url><loc>https://brand.example/about</loc></url>
      <url><loc>https://brand.example/products/vitamin-c-serum</loc></url>
      <url><loc>https://brand.example/products/hydrating-gel</loc></url>
    </urlset>"""
    children, urls = parse_sitemap_xml(urlset_xml, max_urls=10)
    assert children == []
    # Product URLs are prioritized ahead of /about
    assert urls[0].endswith("/products/vitamin-c-serum")
    assert len(urls) == 3

    index_xml = """<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <sitemap><loc>https://brand.example/sitemap-products.xml</loc></sitemap>
    </sitemapindex>"""
    children2, urls2 = parse_sitemap_xml(index_xml, max_urls=10)
    assert children2 == ["https://brand.example/sitemap-products.xml"]
    assert urls2 == []


def test_structured_data_product_and_service_extraction() -> None:
    html = """
    <html><head>
      <script type="application/ld+json">
      {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": "Hydrating Serum",
        "sku": "HS-001",
        "category": "Facial Serums",
        "offers": {
          "@type": "Offer",
          "price": "39.99",
          "priceBeforeDiscount": "49.99",
          "priceCurrency": "USD",
          "availability": "https://schema.org/InStock"
        }
      }
      </script>
      <script type="application/ld+json">
      {
        "@context": "https://schema.org",
        "@type": "Service",
        "name": "Custom Skin Consultation",
        "description": "1-on-1 dermatologist consultation."
      }
      </script>
    </head><body></body></html>
    """
    entities, meta = extract_structured_entities_from_html("https://brand.example/p/serum", html)
    assert len(entities) == 2
    prod = entities[0]
    assert prod.entity_type == "product"
    assert prod.product_name == "Hydrating Serum"
    assert prod.current_price == Decimal("39.99")
    assert prod.original_price == Decimal("49.99")
    assert prod.currency == "USD"
    assert prod.is_on_sale is True
    assert prod.availability_status == "in_stock"

    svc = entities[1]
    assert svc.entity_type == "service"
    assert svc.product_name == "Custom Skin Consultation"
    assert "Product" in meta["jsonld_types"]


def test_ecommerce_heuristic_fallback_extraction() -> None:
    html = """
    <html>
      <head><title>Glow Cream</title></head>
      <body>
        <h1>Glow Cream</h1>
        <p><del>$50.00</del> <span>$40.00</span></p>
        <p>Limited time offer — 20% off!</p>
        <button>Add to Cart</button>
      </body>
    </html>
    """
    adapter = EcommerceAdapter()
    fetched = FetchedResource(
        final_url="https://brand.example/products/glow-cream",
        http_status=200,
        content_type="text/html",
        body=html,
    )
    obs = adapter.extract_content(
        AdapterResource(url="https://brand.example/products/glow-cream"), fetched
    )
    assert len(obs.products) == 1
    p = obs.products[0]
    assert p.current_price == Decimal("40.00")
    assert p.original_price == Decimal("50.00")
    assert p.currency == "USD"
    assert p.is_on_sale is True
    assert p.availability_status == "in_stock"
    assert p.promo_text is not None


def test_decimal_price_change_math_and_guards() -> None:
    # Exact -20.00% decrease
    dec = compute_price_change_metrics(
        previous_price=Decimal("49.99"),
        current_price=Decimal("39.99"),
        previous_currency="USD",
        current_currency="USD",
    )
    assert dec is not None
    assert dec["direction"] == "price_decreased"
    assert dec["absolute_difference"] == "-10.00"
    assert dec["percentage_change"] == "-20.00"

    # Zero previous price guard
    assert (
        compute_price_change_metrics(
            previous_price=Decimal("0.00"),
            current_price=Decimal("10.00"),
            previous_currency="USD",
            current_currency="USD",
        )
        is None
    )

    # Currency mismatch guard (never mix currencies)
    assert (
        compute_price_change_metrics(
            previous_price=Decimal("49.99"),
            current_price=Decimal("45.00"),
            previous_currency="USD",
            current_currency="EUR",
        )
        is None
    )

    assert compute_discount_percentage(Decimal("50.00"), Decimal("40.00")) == Decimal("20.00")
    assert parse_decimal_price("$1,299.50") == Decimal("1299.50")


def test_content_hash_and_fingerprint_determinism() -> None:
    assert compute_content_hash("Hello   World\n\t") == compute_content_hash("Hello World")
    org_id = uuid.uuid4()
    comp_id = uuid.uuid4()
    fp1 = compute_event_fingerprint(
        organization_id=org_id,
        competitor_id=comp_id,
        resource_url="https://brand.example/p/1",
        event_type="price_decreased",
        previous_value={"price": "49.99"},
        current_value={"price": "39.99"},
    )
    fp2 = compute_event_fingerprint(
        organization_id=org_id,
        competitor_id=comp_id,
        resource_url="https://brand.example/p/1",
        event_type="price_decreased",
        previous_value={"price": "49.99"},
        current_value={"price": "39.99"},
    )
    assert fp1 == fp2
