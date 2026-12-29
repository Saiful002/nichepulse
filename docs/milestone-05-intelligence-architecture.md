# SignalIntel — Milestone 05: Market Intelligence & Insights Engine Architecture

## 1. Overview

Milestone 05 transforms verified Milestone 04 competitor observations (`normalized_products`, `price_snapshots`, `detected_changes`, `raw_observations`) into structured, evidence-backed business intelligence across 10 analytical dimensions. Deterministic Python calculations handle all aggregations, pricing math, opportunity scoring, and evidence-support classification; Google Gemini (`google-genai`, single configurable `GEMINI_MODEL`) performs bounded semantic interpretation and strategic recommendation synthesis.

---

## 2. Architecture Diagrams

### 2.1 Overall Intelligence Engine Architecture

```mermaid
flowchart TD
    M04["Milestone 04 Verified Observations"] --> COV["Data Coverage & Evidence Validation"]
    COV --> ORCH["Intelligence Orchestrator (Failure-Isolated)"]
    ORCH --> A1["Market Trend Analyzer"]
    ORCH --> A2["Pricing Analyzer"]
    ORCH --> A3["Product Launch Analyzer"]
    ORCH --> A4["Sentiment & Complaint Analyzer"]
    ORCH --> A5["Product Opportunity Analyzer"]
    ORCH --> A6["Advertising & Supplier Analyzers"]
    ORCH --> A7["Competitor Strategy Analyzer"]
    A1 & A2 & A3 & A4 & A5 & A6 & A7 --> REC["Strategic Recommendation Engine"]
    REC --> DB["PostgreSQL (7 RLS-Protected M05 Tables)"]
    DB --> UI["SignalIntel Intelligence Dashboard (Next.js JS)"]
```

### 2.2 End-to-End Intelligence Processing Pipeline

```mermaid
flowchart LR
    API["POST /api/v1/intelligence/runs (202)"] --> Q["Redis Queue (BRPOPLPUSH)"]
    Q --> W["intelligence-worker"]
    W --> RLS["Set Tenant RLS Context"]
    RLS --> STAGE1["1. Coverage Assessment"]
    STAGE1 --> STAGE2["2. Deterministic Analyzers"]
    STAGE2 --> STAGE3["3. Gemini Semantic Interpretation"]
    STAGE3 --> STAGE4["4. Hallucination ID Filtering"]
    STAGE4 --> STAGE5["5. Evidence Linking & Deduplication"]
    STAGE5 --> STAGE6["6. Strategic Recommendations"]
```

### 2.3 Evidence Validation & Data Coverage Flow

```mermaid
flowchart TD
    REQ["Run Request (org_id, market_id, period)"] --> Q1["Count Monitored Competitors & Approved Sources"]
    Q1 --> Q2["Count Valid Raw Observations & Priced Products"]
    Q2 --> Q3["Count Review / Ad / Supplier Observations"]
    Q3 --> GAP["Identify Missing Evidence Categories"]
    GAP --> DISC["Attach Scope Disclaimer"]
    DISC --> SAVE["Persist data_coverage_json on intelligence_runs"]
```

### 2.4 Market Trend Detection Pipeline

```mermaid
flowchart LR
    P["Normalized Products & Changes"] --> GRP["Group by Product Category"]
    GRP --> STAT["Compute Competitor Count, Product Count & Change Velocity"]
    STAT --> CLS["Classify: emerging_trend / active_movement / stable"]
    CLS --> GEM["Optional Gemini Semantic Interpretation"]
    GEM --> MT["Persist market_trends + intelligence_insights + insight_evidence"]
```

### 2.5 Pricing Intelligence & Comparable Matching Pipeline

```mermaid
flowchart TD
    PROD["Normalized Products (by Currency)"] --> MATCH["classify_product_comparability()"]
    MATCH --> CALC["Deterministic Decimal Min / Max / Avg / Discount Stats"]
    CALC --> CHG["Link price_decreased / price_increased Detected Changes"]
    CHG --> GEM["Optional Gemini Pricing Interpretation"]
    GEM --> INS["Persist Pricing Insight + Traceable URLs"]
```

### 2.6 Product Launch & Portfolio Analysis Flow

```mermaid
flowchart LR
    EVT["product_discovered Events"] --> NEW["Products First Observed in Window"]
    NEW --> DIST["Distinguish first_observed_at vs Confirmed Launch Date"]
    DIST --> INS["Persist Product Launch Insight + Source Evidence"]
```

### 2.7 Sentiment & Complaint Analysis Flow

```mermaid
flowchart TD
    REV["Authorized Review Observations"] --> CHECK{"Sample Size >= MIN_REVIEW_SAMPLE_SIZE?"}
    CHECK -->|No| LIM["Record Transparent Data-Limitation SentimentAnalysis (0 fabricated quotes)"]
    CHECK -->|Yes| CLUST["Aggregate Sentiment Counts & Recurring Pain Points"]
    CLUST --> INS["Persist Sentiment & Complaint Insights"]
```

### 2.8 Product Opportunity Discovery & Deterministic Scoring Flow

```mermaid
flowchart LR
    SIG["Observed Gaps, Pricing Spread & Category Signals"] --> DIM["6-Dimension Assessment (25+20+20+15+10+10)"]
    DIM --> SCORE["compute_opportunity_score() -> 0..100"]
    SCORE --> CLS["high_priority / promising / exploratory / weakly_supported"]
    CLS --> FP["Canonical Fingerprint Deduplication"]
    FP --> OPP["Persist product_opportunities (Workflow Status)"]
```

### 2.9 Advertising & Supplier Intelligence Compliance Flow

```mermaid
flowchart TD
    SRC["Check Authorized public_advertising_library / supplier_directory Sources"] --> HAS{"Authorized Observations Present?"}
    HAS -->|No| NONE["Emit Data-Limitation Notice (Never Infer Ad Spend, ROAS, or Unverified Suppliers)"]
    HAS -->|Yes| EXT["Extract Permitted Public Messaging / Supplier Signals"]
    EXT --> INS["Persist Evidence-Linked Insights"]
```

### 2.10 Strategic Recommendation Generation & Workflow

```mermaid
flowchart LR
    INS["Validated Run Insights"] --> GEM["Gemini RecommendationBatchAI (Bounded IDs)"]
    GEM --> FILT["filter_hallucinated_ids()"]
    FILT --> FALL["Deterministic Fallback if Gemini Unavailable"]
    FALL --> REC["Persist strategic_recommendations"]
    REC --> WF["User Workflow: new -> saved -> in_review -> accepted / dismissed / completed"]
```

### 2.11 Gemini Integration & Prompt-Injection Protection

```mermaid
flowchart TD
    RAW["Untrusted External Observation Payloads"] --> WRAP["Wrap inside <UNTRUSTED_EVIDENCE_DATA> Delimiters"]
    WRAP --> PROMPT["Versioned System Prompt (2026-12-m05-v1)"]
    PROMPT --> API["GeminiService.generate_structured()"]
    API --> VAL["Pydantic v2 Schema Validation + Hallucination ID Strip"]
    VAL --> LOG["Record Token Usage in ai_usage_logs"]
```

### 2.12 Multi-Tenant PostgreSQL RLS & Data Isolation Model

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ INTELLIGENCE_RUNS : owns
    INTELLIGENCE_RUNS ||--o{ INTELLIGENCE_INSIGHTS : produces
    INTELLIGENCE_INSIGHTS ||--o{ INSIGHT_EVIDENCE : cites
    INTELLIGENCE_RUNS ||--o{ MARKET_TRENDS : detects
    INTELLIGENCE_RUNS ||--o{ SENTIMENT_ANALYSES : summarizes
    INTELLIGENCE_RUNS ||--o{ PRODUCT_OPPORTUNITIES : scores
    INTELLIGENCE_RUNS ||--o{ STRATEGIC_RECOMMENDATIONS : advises
```

### 2.13 Durable Redis Worker Execution Sequence

```mermaid
sequenceDiagram
    participant Client
    participant FastAPI
    participant Redis
    participant Worker as intelligence-worker
    participant Postgres as PostgreSQL (RLS)
    Client->>FastAPI: POST /api/v1/intelligence/runs
    FastAPI->>Postgres: Insert intelligence_runs (queued)
    FastAPI->>Redis: LPUSH signalintel:intelligence:queue
    FastAPI-->>Client: 202 Accepted
    Worker->>Redis: BRPOPLPUSH queue -> processing
    Worker->>Postgres: SET LOCAL app.current_organization_id
    Worker->>Postgres: Execute Analyzers (_commit_with_rls per stage)
    Worker->>Redis: LREM processing payload
```
