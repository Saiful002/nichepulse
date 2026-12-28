# SignalIntel — Data Source Governance (Milestone 03)

## 1. Governance Principle: Fail-Closed by Default
Registering a URL **never** authorizes automated collection. Every `DataSource` starts with `lifecycle_status='pending'` and `SourcePolicy v1` set to `access_policy_status='unknown'`.

```mermaid
flowchart LR
    U["Tenant submits ReviewRequest (new_data_source)"] --> Q["Platform Admin Review Queue"]
    Q -->|Approve| DS["Global DataSource created (policy v1 = unknown)"]
    DS --> PR["Admin records SourcePolicy v2 (terms, robots, methods, expiry)"]
    PR --> EL["evaluate_source_eligibility()"]
    EL -->|"approved + allowed + unexpired + method/category match"| OK["eligible: true (ready for M04)"]
    EL -->|"unknown / expired / restricted / prohibited"| NO["eligible: false (blocked)"]
```

## 2. Deterministic Eligibility Evaluator (`M03.29`)
`evaluate_source_eligibility()` fails closed whenever:
- `source.lifecycle_status != 'approved'`
- No `SourcePolicy` exists or `access_policy_status not in ('allowed', 'allowed_with_conditions')`
- `review_expires_at` is missing or in the past
- Requested `collection_method` is `not_configured` or not in `allowed_collection_methods`
- Requested intelligence category is not in `permitted_data_categories`
- Requested `reuse_scope` exceeds policy `reuse_scope`

## 3. URL Validation & Future SSRF Requirements (`M03.12`)
Milestone 03 performs zero outbound HTTP requests. `normalize_website_url()` enforces HTTP/HTTPS only, rejects embedded credentials, localhost, `.local`/`.internal`, and all raw/private/loopback/link-local IP addresses. Future Milestone 04 collection workers must additionally enforce DNS resolution validation, resolved IP blocking, redirect re-validation, DNS rebinding protection, timeouts, and response size caps.
