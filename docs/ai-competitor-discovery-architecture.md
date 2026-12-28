# AI-Powered Automatic Competitor Discovery Architecture (M03E.71 & M03E.72)

## 1. Architectural Overview

SignalIntel's Automatic Competitor Discovery Engine extends Milestone 03 with an evidence-backed, market-aware, asynchronous discovery pipeline powered exclusively by **Google Gemini** (`google-genai` SDK) with **Google Search grounding**.

### Strict Separation of Concerns
- **AI Research Layer (`GeminiService`):** Analyzes untrusted extracted website content, generates bounded search plans, runs Google Search-grounded competitor research, and scores 6 relevance dimensions with evidence references.
- **Deterministic Backend Layer (`competitor_discovery_service` & `competitor_service`):** Validates identities, filters by authoritative target market, computes the deterministic 0–100 relevance score, enforces the evidence quality gate and minimum threshold (`>= 75`), deduplicates against own brands / existing competitors / shared marketplaces, acquires a workspace-level `SELECT ... FOR UPDATE` lock, and persists eligible competitors (`<= 5` AI-discovered, `<= 10` total).
- **Gemini NEVER:** writes directly to PostgreSQL, approves global brands, creates/approves data sources, or overrides workspace limits.

---

## 2. Workflow Diagrams (M03E.72)

### 2.1 Complete Automatic Discovery Workflow
```mermaid
flowchart TD
    A["User clicks Discover with AI"] --> B["GET /competitors/discovery/availability"]
    B --> C["POST /competitors/discovery/jobs (HTTP 202)"]
    C --> D["Persist Job (queued) + Push to Redis Queue"]
    D --> E["Durable Discovery Worker (BRPOPLPUSH)"]
    E --> F["Set PostgreSQL RLS Tenant Context"]
    F --> G["Resolve Business Profile & Target Market"]
    G --> H["Website Analysis (Cache or SSRF-Safe Retrieval + Gemini)"]
    H --> I["Search Query Plan + Grounded Competitor Research"]
    I --> J["Identity, Market & Evidence Validation"]
    J --> K["Batched Gemini Dimension Scoring + Deterministic Sum"]
    K --> L["Duplicate Filter + Transactional Capacity Lock"]
    L --> M["Auto-Add Eligible Competitors + Audit Logs"]
    M --> N["Dashboard Polls Progress & Displays Results"]
```

### 2.2 Website Analysis Pipeline
```mermaid
flowchart LR
    U["Business Website URL"] --> V["SSRF Validation (Scheme, Port, DNS, Private IP Block)"]
    V --> R["robots.txt Check"]
    R --> F["Bounded Fetch (<=8 same-site pages, <=15s, <=2MB, <=3 redirects)"]
    F --> X["BeautifulSoup Extraction (Strip nav/footer/scripts/cookies)"]
    X --> W["Wrap in UNTRUSTED_WEBSITE_CONTENT"]
    W --> G["Gemini Structured Business Understanding"]
    G --> C["Persist Tenant-Isolated Cache (168h TTL)"]
```

### 2.3 Gemini Research Workflow
```mermaid
flowchart TD
    BP["Structured Business Analysis"] --> SP["Step 1: Search Plan Generation (<=8 queries)"]
    SP --> GR["Step 2: Gemini Google Search Grounding Call"]
    GR --> GM["Extract Real Grounding Chunks & Citations"]
    GR --> SE["Step 3: Structured Candidate Extraction (Same Model)"]
    GM --> AL["Verified Citation URL Allowlist"]
    SE --> CP["Candidate Pool (<=25 candidates)"]
    AL --> CP
```

### 2.4 Candidate Validation Workflow
```mermaid
flowchart TD
    C["Raw Candidate"] --> O{"Matches Own Brand?"}
    O -->|Yes| R1["Reject: Own Brand"]
    O -->|No| M{"Shared Marketplace Domain?"}
    M -->|Yes| R2["Reject: Marketplace"]
    M -->|No| W{"Valid Official URL?"}
    W -->|No| R3["Insufficient Evidence"]
    W -->|Yes| D{"Active or Archived Duplicate?"}
    D -->|Yes| R4["Skip: Duplicate"]
    D -->|No| E{"Has Verified Grounding Citation?"}
    E -->|No| R5["Insufficient Evidence"]
    E -->|Yes| MK{"Serves Target Market?"}
    MK -->|No| R6["Reject: Market Mismatch"]
    MK -->|Yes| OK["Status: Validated"]
```

### 2.5 Relevance Ranking Workflow
```mermaid
flowchart LR
    V["Validated Candidates"] --> GE["Batched Gemini 6-Dimension Evaluation"]
    GE --> DS["Deterministic Backend Sum (30+25+15+10+10+10 = 100)"]
    DS --> QG{"Passes Evidence Quality Gate & Score >= 75?"}
    QG -->|No| SK["below_threshold / insufficient_evidence"]
    QG -->|Yes| RK["Sort: Score DESC, Type Priority DESC, Evidence DESC, Name ASC"]
```

### 2.6 Competitor Capacity Enforcement
```mermaid
flowchart TD
    REQ["Manual Add / AI Auto-Add / Restore"] --> LK["SELECT organizations.id FOR UPDATE"]
    LK --> CNT["Count Active Total & Active AI Competitors"]
    CNT --> F["available_auto = max(0, min(5 - active_auto, 10 - active_total))"]
    F --> CHK{"Slots Available?"}
    CHK -->|No| BLK["Reject / Mark capacity_exceeded"]
    CHK -->|Yes| INS["Insert / Restore Competitor & Commit"]
```

### 2.7 Background Job Lifecycle
```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running: Worker picks job
    queued --> cancelled: User cancels
    running --> cancelled: Cancelled before persistence
    running --> completed: All requested slots filled
    running --> completed_with_partial_results: Fewer eligible candidates
    running --> failed: Provider / validation / auth error
    completed --> [*]
    completed_with_partial_results --> [*]
    failed --> [*]
    cancelled --> [*]
```

### 2.8 Global Brand Integration
```mermaid
flowchart TD
    EC["Eligible Candidate"] --> LU["Match Approved Global Brand (Domain, Name, Alias)"]
    LU -->|Matched| REUSE["Link brand_id -> tracking_status = configured"]
    LU -->|No Match| PRIV["Keep Private (brand_id = NULL) -> tracking_status = pending_review"]
    REUSE --> NOAPP["Never Auto-Approve Data Sources"]
    PRIV --> NOAPP
```

### 2.9 Automatic Competitor Persistence
```mermaid
flowchart LR
    AUTH["Revalidate User Membership & Permission"] --> LOCK["Acquire Workspace Row Lock"]
    LOCK --> IDEM["Check discovery_candidate_id Idempotency"]
    IDEM --> SAVE["Insert Competitor (addition_method = ai_discovery)"]
    SAVE --> AUD["Record Audit Event (competitor.auto_added)"]
```

### 2.10 Failure & Cancellation Handling
```mermaid
flowchart TD
    ERR["Error or Cancellation"] --> C1{"Already in adding_competitors?"}
    C1 -->|Yes| FIN["Finish or Roll Back Atomic Transaction"]
    C1 -->|No| AB["Abort Safely (0 Partial Competitors)"]
    AB --> ST["Persist Status (failed / cancelled) + Safe Error Code"]
    ST --> LOG["Record Audit Event + AI Usage Log"]
```

---

## 3. Security, Privacy & Governance
- **Tenant Isolation:** PostgreSQL `ENABLE` + `FORCE ROW LEVEL SECURITY` on `business_website_analyses`, `competitor_discovery_jobs`, `competitor_discovery_candidates`, `competitor_discovery_evidence`, and `ai_usage_logs` under restricted `nichepulse_app`.
- **SSRF Protection:** Strict HTTP/HTTPS, ports 80/443, DNS resolution IP checks blocking private/loopback/link-local/metadata ranges, and per-hop redirect validation.
- **Prompt Injection Defense:** External HTML and candidate descriptions wrapped in neutralized delimiter tags (`<UNTRUSTED_WEBSITE_CONTENT>`, `<UNTRUSTED_CANDIDATE_DATA>`).
- **Source Governance:** AI discovery evidence is stored privately in `competitor_discovery_evidence` and never auto-approves global `DataSource` or `SourcePolicy` records.
