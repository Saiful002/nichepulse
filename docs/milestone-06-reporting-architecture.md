# SignalIntel — Milestone 06: Automated Intelligence Reports & Delivery Architecture

## 1. Overview

Milestone 06 transforms validated Milestone 05 intelligence (`intelligence_insights`, `market_trends`, `sentiment_analyses`, `product_opportunities`, `strategic_recommendations`, `insight_evidence`) and Milestone 04 pricing snapshots into immutable, versioned, professionally styled **HTML previews and PDF publications**, complete with timezone-aware recurring scheduling, email delivery with signed download links and PDF attachments, secure tenant-isolated storage, and subscription entitlement readiness.

---

## 2. Workflow Diagrams (15 Core Flows)

### 2.1 Complete Report Generation Pipeline

```mermaid
flowchart TD
    REQ["POST /api/v1/reports (202)"] --> Q["Redis Queue (signalintel:reports:queue)"]
    Q --> W["report-worker"]
    W --> S1["1. Assemble Immutable Snapshot from M05/M04"]
    S1 --> S2["2. Gemini Executive Summary (Structured JSON)"]
    S2 --> S3["3. Render XSS-Safe HTML Preview"]
    S3 --> S4["4. Render ReportLab PDF + Charts"]
    S4 --> S5["5. Validate PDF Integrity, Pages & Size"]
    S5 --> S6["6. Store Artifacts in Tenant Storage"]
    S6 --> S7["7. Dispatch Email Deliveries (Optional)"]
```

### 2.2 Weekly Report Scheduling

```mermaid
flowchart LR
    T["report-scheduler (60s tick)"] --> FN["SECURITY DEFINER scheduler_list_due_report_schedules()"]
    FN --> RLS["Open Tenant RLS Session"]
    RLS --> KEY["Build schedule_execution_key (sched:id:YYYYMMDDTHHMM)"]
    KEY --> CRE["create_report() with Idempotency Check"]
    CRE --> ADV["Advance next_run_at (+7d in Workspace IANA TZ)"]
```

### 2.3 Monthly Report Scheduling (Month-End Safe)

```mermaid
flowchart LR
    CFG["day_of_month (1..31) + IANA TZ"] --> CLAMP["Clamp to calendar.monthrange(year, month)[1]"]
    CLAMP --> UTC["Convert Local Wall Time -> UTC"]
    UTC --> EXEC["Execute Previous calendar_month Window"]
```

### 2.4 Custom Report Creation Flow

```mermaid
flowchart TD
    UI["Reports Dashboard Modal"] --> VAL["Validate Type, Market, Competitors, Custom Period & Sections"]
    VAL --> SNAP["Freeze Configuration + Intro/Executive Notes"]
    SNAP --> JOB["Queue ReportGenerationJob (HTTP 202)"]
```

### 2.5 Intelligence Data Assembly

```mermaid
flowchart TD
    M05["M05 Insights, Trends, Sentiment, Opportunities, Recommendations"] --> FILT["Filter by org_id, market, competitors, UTC period"]
    M04["M04 Normalized Products & Detected Changes"] --> CCY["Group Prices Strictly by Currency (Never Mix Currencies)"]
    FILT & CCY --> HIST["Compute Period-over-Period Deltas"]
    HIST --> COV["Attach compute_data_coverage() & Scope Disclaimer"]
    COV --> FREEZE["Freeze report_data_snapshot_json"]
```

### 2.6 Gemini Executive Summary Generation

```mermaid
flowchart LR
    SNAP["Compact Verified Evidence Package"] --> WRAP["Wrap in <UNTRUSTED_EVIDENCE_DATA>"]
    WRAP --> GEM["GeminiService (gemini-3.5-flash-lite)"]
    GEM --> HAL["filter_hallucinated_ids()"]
    HAL --> LOG["Record Tokens in ai_usage_logs"]
    GEM -->|Unavailable| FB["Deterministic Executive Summary Fallback"]
```

### 2.7 HTML Report Rendering

```mermaid
flowchart LR
    SNAP["Frozen Snapshot"] --> ESC["html.escape() Every Text Field"]
    ESC --> SVG["Inline SVG Bar Charts (Data-Backed Only)"]
    SVG --> HTML["Responsive Print-Friendly HTML5 Document"]
    HTML --> IFRAME["Sandboxed Preview iframe (No Scripts)"]
```

### 2.8 PDF Generation & Quality Validation

```mermaid
flowchart TD
    SNAP["Frozen Snapshot"] --> RL["ReportLab Multi-Page Builder (Cover, Header/Footer, Tables, Vector Charts)"]
    RL --> V1["Check %PDF- Header & %%EOF Trailer"]
    V1 --> V2["Check Size <= REPORT_MAX_PDF_SIZE_MB"]
    V2 --> V3["Check Page Count 1..REPORT_MAX_PAGES & /Type /Page"]
    V3 -->|Pass| READY["Mark report_status = ready"]
    V3 -->|Fail| FAIL["Mark report_status = failed"]
```

### 2.9 Secure Report Storage

```mermaid
flowchart LR
    ART["HTML & PDF Bytes"] --> KEY["org_<hex>/report_<hex>_v<N>.(html|pdf)"]
    KEY --> GUARD["Path Traversal & Extension Allowlist Check"]
    GUARD --> VOL["Shared Volume (/app/storage/reports)"]
```

### 2.10 Email Delivery Flow

```mermaid
flowchart TD
    REC["Verified, Active, Non-Unsubscribed Recipients"] --> IDEM["Deterministic idempotency_key (deliv:report:email)"]
    IDEM --> SIGN["Generate Short-Lived HMAC Signed Link"]
    SIGN --> ATT["Attach PDF if <= REPORT_EMAIL_MAX_ATTACHMENT_MB"]
    ATT --> SMTP["EmailService (Gmail SMTP / Mailpit / Resend)"]
    SMTP --> ST["Record Honest Status: sent or failed"]
```

### 2.11 Delivery Retry & Failure Recovery

```mermaid
flowchart LR
    FAIL["Failed ReportDelivery"] --> CHK{"attempt_count < REPORT_EMAIL_MAX_RETRIES?"}
    CHK -->|Yes| RETRY["POST /deliveries/{id}/retry"]
    RETRY --> SEND["Re-attempt Dispatch & Increment attempt_count"]
    CHK -->|No| BLOCK["Reject Retry (Max Attempts Reached)"]
```

### 2.12 Immutable Report Versioning

```mermaid
flowchart LR
    V1["Finalized Report v1 (Immutable Snapshot + Template v1)"] --> REG["POST /reports/{id}/regenerate"]
    REG --> V2["New Report v2 (parent_report_id = v1.id, version_number = 2)"]
    V1 & V2 --> HIST["GET /reports/{id}/versions"]
```

### 2.13 Secure Report Downloads

```mermaid
flowchart TD
    AUTH["Authenticated Session + X-Organization-ID"] --> RBAC["Permission.REPORTS_READ + Tenant RLS"]
    RBAC --> AUDIT["Record report.downloaded in audit_logs"]
    SIGNED["Email Link ?token=..."] --> HMAC["Verify HMAC-SHA256 + Expiration + report_id"]
    HMAC --> RLS["Bind Tenant RLS Context"]
    RLS --> AUDIT
    AUDIT --> PDF["Stream application/pdf"]
```

### 2.14 Multi-Tenant Authorization & PostgreSQL RLS

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ REPORT_TEMPLATES : customizes
    ORGANIZATIONS ||--o{ REPORT_SCHEDULES : configures
    ORGANIZATIONS ||--o{ REPORTS : owns
    REPORTS ||--o{ REPORT_GENERATION_JOBS : tracks
    ORGANIZATIONS ||--o{ REPORT_RECIPIENTS : authorizes
    REPORTS ||--o{ REPORT_DELIVERIES : delivers
```

### 2.15 Report Retention & Archival

```mermaid
flowchart LR
    READY["Ready Report"] --> DEL["DELETE /api/v1/reports/{id}"]
    DEL --> ARCH["Set report_status = archived & archived_at = NOW()"]
    ARCH --> AUD["Log report.archived Audit Event"]
    ARCH --> RET["Retained per REPORT_RETENTION_DAYS (default 365d)"]
```
