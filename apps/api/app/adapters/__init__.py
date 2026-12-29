"""Source adapter registry supporting Website, Sitemap, Structured Data, and Ecommerce adapters."""

from app.adapters.base import BaseSourceAdapter
from app.adapters.ecommerce_adapter import EcommerceAdapter, WebsiteAdapter
from app.adapters.sitemap_adapter import SitemapAdapter
from app.adapters.structured_data_adapter import StructuredDataAdapter

_ADAPTER_REGISTRY: dict[str, type[BaseSourceAdapter]] = {
    "official_website": WebsiteAdapter,
    "ecommerce_catalog": EcommerceAdapter,
    "product_page": EcommerceAdapter,
    "pricing_page": EcommerceAdapter,
    "sitemap": SitemapAdapter,
    "structured_data": StructuredDataAdapter,
    "blog": WebsiteAdapter,
    "press_release": WebsiteAdapter,
}


def get_adapter_for_source_type(source_type: str) -> BaseSourceAdapter:
    """Resolve the appropriate modular source adapter for a registered DataSource type."""
    adapter_cls = _ADAPTER_REGISTRY.get(source_type, WebsiteAdapter)
    return adapter_cls()


__all__ = [
    "BaseSourceAdapter",
    "EcommerceAdapter",
    "SitemapAdapter",
    "StructuredDataAdapter",
    "WebsiteAdapter",
    "get_adapter_for_source_type",
]
