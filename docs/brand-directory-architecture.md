# SignalIntel — Brand Directory & Shared Identity Architecture (Milestone 03)

## 1. Canonical Global Brand vs. Tenant Competitor Tracking
To avoid redundant global brand records while preserving strict tenant privacy, SignalIntel separates **approved canonical brands** (`brands`, `brand_aliases`, `brand_domains`, `brand_industries`) from **tenant-owned tracking relationships** (`competitors`, `organization_brands`).

```mermaid
flowchart LR
    OrgA["Workspace A (private notes, priority: high)"] --> CompA["competitors (Org A)"]
    OrgB["Workspace B (private notes, priority: low)"] --> CompB["competitors (Org B)"]
    CompA --> BrandX["Global Canonical Brand X (approved public metadata)"]
    CompB --> BrandX
```

## 2. Duplicate Detection & Controlled Brand Merge
- `brand_service.find_duplicate_candidates` checks normalized names, aliases, and non-marketplace domains.
- Shared marketplace/social domains (`amazon.com`, `sephora.com`, `ulta.com`, `instagram.com`, etc.) are explicitly excluded from brand identity matching.
- **Controlled Merge Workflow (`POST /api/v1/admin/brands/{id}/merge-preview` & `/merge`):**

```mermaid
flowchart TD
    S["Admin requests Merge Preview (Source -> Target)"] --> C{"Any tenant tracks BOTH in same market?"}
    C -- "Yes" --> B["Block merge (409) to protect private notes & overrides"]
    C -- "No" --> M["Transactional re-point of sources, competitors, org_brands"]
    M --> A["Preserve source name as 'former' alias on Target"]
    A --> D["Mark Source status='merged', merged_into_brand_id=Target"]
```
