# SignalIntel — Milestone 04 Data Collection & Intelligence Engine Architecture (M04.77 & M04.78)

## 1. System Architecture Overview

SignalIntel's Data Collection & Intelligence Engine collects public competitor data strictly from **governance-approved sources**, stores immutable raw observations, normalizes products/services and Decimal prices, computes deterministic SHA-256 content hashes, detects changes with fingerprint deduplication, preserves append-only historical snapshots, and invokes Google Gemini **only** for semantic interpretation of newly detected changes.

---

## 2. Workflow Diagrams (M04.78 — All 13 Required Workflows)

### 2.1 Complete Data Collection Workflow
```mermaid
flowchart TD
    T["Manual Trigger or Scheduler"] --> G["Governance Check (M03 SourcePolicy)"]
    G --> J["Queue CollectionJob (PostgreSQL + Redis)"]
    J --> W["Collection Worker (BRPOPLPUSH + RLS Context)"]
    W --> A["Resolve Source Adapter"]
    A --> D["Discover Bounded URLs"]
    D --> F["SSRF + robots.txt + Conditional HTTP GET"]
    F --> R["Store Immutable RawObservation"]
    R --> N["Normalize Products, Services, Variants & Decimal Prices"]
    N --> C["Deterministic Hashing & Change Detection"]
    C --> S["Append ProductSnapshot & PriceSnapshot"]
    C --> AI["Gemini Enrichment (New Changes Only)"]
    S --> UI["Collection Dashboard, Price Charts & Change Feed"]
    AI --> UI
```

### 2.2 Source Registration & Approval Workflow
```mermaid
flowchart LR
    U["Workspace User Registers URL"] --> CHK{"Approved Global DataSource Exists?"}
    CHK -->|Yes| SUB["Create SourceSubscription (Active)"]
    CHK -->|No| REV["Create ReviewRequest (pending_review)"]
    REV --> ADM["Platform Admin Reviews Policy & Approves"]
    ADM --> SUB
```

### 2.3 Scheduled Collection Workflow
```mermaid
flowchart TD
    SC["Collection Scheduler Loop"] --> FN["scheduler_list_active_source_subscriptions()"]
    FN --> DUE{"Elapsed >= daily/weekly Interval?"}
    DUE -->|No| SKIP["Skip Until Next Tick"]
    DUE -->|Yes| ACT{"Active Job Running?"}
    ACT -->|Yes| SKIP
    ACT -->|No| Q["Create Scheduled CollectionJob + Enqueue Redis"]
```

### 2.4 Manual Collection Workflow
```mermaid
flowchart LR
    REQ["POST /api/v1/collection/jobs"] --> PERM["Verify SOURCES_CONFIGURE Permission"]
    PERM --> GOV["Verify Competitor Active + Policy Eligible"]
    GOV --> CAP["Check Max Concurrent Jobs & No Active Duplicate"]
    CAP --> ACC["Insert Job + Push Redis + Return HTTP 202"]
```

### 2.5 Source Adapter Processing
```mermaid
flowchart LR
    ST["DataSource.source_type"] --> REG["Adapter Registry"]
    REG --> WA["WebsiteAdapter"]
    REG --> SA["SitemapAdapter"]
    REG --> SD["StructuredDataAdapter (JSON-LD)"]
    REG --> EA["EcommerceAdapter"]
    WA --> OUT["Validated AdapterObservationOutput"]
    SA --> OUT
    SD --> OUT
    EA --> OUT
```

### 2.6 Product & Service Discovery Workflow
```mermaid
flowchart TD
    HTML["Permitted HTML / XML"] --> JL{"Schema.org JSON-LD Present?"}
    JL -->|Yes| EXT1["Extract Product / Offer / AggregateOffer / Service"]
    JL -->|No| EXT2["Generic Ecommerce / Service Heuristic Extractor"]
    EXT1 --> DED["Canonicalize & Deduplicate by Product URL"]
    EXT2 --> DED
```

### 2.7 Data Normalization Workflow
```mermaid
flowchart LR
    RAW["Extracted Product / Service"] --> CUR["Validate ISO Currency"]
    CUR --> DEC["Parse Decimal Monetary Values (No Float)"]
    DEC --> VAR["Sync ProductVariants"]
    VAR --> QUAL["Rule-Based Data Quality Status"]
    QUAL --> HASH["Deterministic SHA-256 Product Content Hash"]
```

### 2.8 Price Change Detection Workflow
```mermaid
flowchart TD
    PR["Previous & Current Decimal Prices"] --> G1{"Previous > 0 & Same Currency?"}
    G1 -->|No| NO["Skip Price Comparison"]
    G1 -->|Yes| EQ{"Current == Previous?"}
    EQ -->|Yes| NO
    EQ -->|No| PCT["((current - previous) / previous) * 100"]
    PCT --> EV["Emit price_increased or price_decreased"]
```

### 2.9 Historical Snapshot Workflow
```mermaid
flowchart LR
    OBS["RawObservation (Append-Only)"] --> PS["PriceSnapshot (Append-Only Decimal History)"]
    OBS --> CHG{"Product Content Hash Changed?"}
    CHG -->|Yes| PROD["Create New ProductSnapshot"]
    CHG -->|No| KEEP["Reuse Existing ProductSnapshot"]
```

### 2.10 Background Job Lifecycle
```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running: Worker picks job
    queued --> cancelled: User cancels
    running --> cancelled: User cancels
    running --> completed: All pages succeeded
    running --> completed_with_warnings: Partial page failures
    running --> failed: Governance / total failure
```

### 2.11 Gemini Intelligence Processing
```mermaid
flowchart LR
    DC["Newly Detected Change"] --> SKIP{"Unchanged Hash or AI Disabled?"}
    SKIP -->|Yes| NOAI["Skip Gemini Call (Zero Cost)"]
    SKIP -->|No| WR["Wrap in UNTRUSTED_OBSERVATION_DATA"]
    WR --> GEM["GeminiService.generate_structured()"]
    GEM --> REC["Store ChangeIntelligenceRecord + AIUsageLog"]
```

### 2.12 Collection Failure & Recovery Workflow
```mermaid
flowchart TD
    FAIL["HTTP / Timeout / Robots Error"] --> CNT["Increment failed_resources"]
    CNT --> PRES["Preserve Successful Page Observations"]
    PRES --> MISS{"At Least 1 Page Succeeded?"}
    MISS -->|No| NODELETE["Never Mark Products Removed"]
    MISS -->|Yes| CONF["Increment consecutive_missing_runs (>= threshold -> product_removed_confirmed)"]
```

### 2.13 Tenant Security & Authorization
```mermaid
flowchart LR
    API["Authenticated Request + X-Organization-ID + CSRF"] --> RBAC["Permission Check"]
    RBAC --> RLS["PostgreSQL set_config(app.current_organization_id, true)"]
    RLS --> DB["FORCE RLS on All 8 M04 Tables (nichepulse_app)"]
```

---

## 3. Data Retention & Security
- Raw observations carry `expires_at = retrieved_at + RAW_OBSERVATION_RETENTION_DAYS` (default 90 days).
- All 8 M04 tables enforce PostgreSQL `ENABLE` + `FORCE ROW LEVEL SECURITY` under restricted non-superuser `nichepulse_app`.
- Every HTTP request and redirect hop validates scheme, port (`80`/`443`), DNS IP resolution (blocking private/loopback/link-local/metadata IPs), response size (`<= 2 MB`), and `robots.txt`.
