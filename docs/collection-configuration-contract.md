# SignalIntel — Collection Configuration Contract (Milestone 03)

## 1. Purpose
`CollectionConfigurationContract` (`apps/api/app/schemas/source_monitoring.py`, built by `monitoring_service.build_collection_contracts()`) defines the versioned internal Pydantic contract that Milestone 04 collection workers and Milestone 05 Gemini analysis pipelines will consume.

- **No public unauthenticated export endpoint is exposed.**
- **No credentials or private workspace notes are included.**
- **Ineligible sources (`eligible: false`) are excluded by default (`eligible_only=True`).**

## 2. Example Contract Payload (`schema_version = "1.0"`)
```json
{
  "schema_version": "1.0",
  "organization_id": "11111111-1111-1111-1111-111111111111",
  "competitor_id": "22222222-2222-2222-2222-222222222222",
  "brand_id": "33333333-3333-3333-3333-333333333333",
  "market": {
    "country_code": "US",
    "language_code": "en-US",
    "currency_code": "USD",
    "timezone": "America/New_York"
  },
  "source": {
    "source_id": "44444444-4444-4444-4444-444444444444",
    "source_type": "ecommerce_catalog",
    "canonical_url": "https://lumeraskin.example/products",
    "collection_method": "authorized_http",
    "policy_version": 1,
    "eligible": true
  },
  "monitoring": {
    "categories": ["product_launches", "product_pricing", "discounts_promotions"],
    "desired_frequency": "weekly",
    "priority": "high"
  },
  "configuration_version": 1
}
```
