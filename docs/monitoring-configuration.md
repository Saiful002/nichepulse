# SignalIntel — Monitoring Configuration & Readiness (Milestone 03)

## 1. Collected vs. Derived Intelligence Categories
11 reference categories are seeded idempotently in `intelligence_categories`:
- **Collected source signals:** `product_launches`, `product_pricing`, `discounts_promotions`, `customer_reviews`, `advertising_intelligence`, `social_content`, `supplier_intelligence`.
- **Derived AI outputs (Gemini, Milestone 05+):** `customer_pain_points`, `market_trends`, `product_demand`, `business_opportunities`.

## 2. Preference Inheritance Resolution
```mermaid
flowchart LR
    Cat["Active Intelligence Categories"] --> WS["Workspace MonitoringPreference (default: enabled, weekly, medium)"]
    WS --> OV{"CompetitorMonitoringOverride exists?"}
    OV -- "Yes" --> ResO["Effective Config (source_of_truth = competitor_override)"]
    OV -- "No" --> ResW["Effective Config (source_of_truth = workspace_default)"]
```

## 3. Configuration Readiness vs. Live Collection
`evaluate_configuration_readiness()` explicitly separates three states:
1. `business_onboarding_complete` — valid profile, industry, primary market, >=1 competitor, enabled monitoring preferences.
2. `collection_config_ready` — `business_onboarding_complete` AND >=1 policy-eligible configured source.
3. `live_collection_operational` — always `false` in Milestone 03 (collection workers arrive in Milestone 04).
