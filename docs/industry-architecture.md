# SignalIntel — Industry Architecture (Milestone 03)

## 1. Hierarchical Taxonomy Design
SignalIntel is **industry-agnostic** by design. Rather than hardcoding skincare logic into the application, industries are modeled as a 3-level tree (`Industry -> Sub-industry -> Niche`) in the global `industries` table.

```mermaid
flowchart TD
    A["Level 1: Beauty & Personal Care"] --> B["Level 2: Skincare"]
    A --> C["Level 2: Haircare"]
    A --> D["Level 2: Cosmetics"]
    A --> E["Level 2: Fragrance"]
    B --> B1["Level 3: Facial Cleansers"]
    B --> B2["Level 3: Moisturizers"]
    B --> B3["Level 3: Serums"]
    B --> B4["Level 3: Sunscreen"]
    B --> B5["Level 3: Acne Care"]
    B --> B6["Level 3: Anti-Aging Skincare"]
    B --> B7["Level 3: Sensitive Skin"]
    B --> B8["Level 3: Body Care"]
```

## 2. Integrity & Validation Rules
- `hierarchy_level` constrained to `1..3` (`ck_industries_hierarchy_level`).
- Self-parenting blocked at DB level (`ck_industries_no_self_parent`) and multi-hop circular hierarchies blocked in `industry_service.py`.
- Archival is preferred over destructive deletion and is blocked if active child nodes or active `business_profiles` reference the industry.
- Additional future-ready top-level industries (`Fashion & Apparel`, `Consumer Electronics`, `Health & Wellness`, `Food & Beverage`, `Home & Living`, `Pet Products`, `Other`) are seeded idempotently via `python -m app.seeds.development_demo`.
