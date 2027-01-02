# SignalIntel — Milestone 07: Subscription, Billing & Monetization Architecture

## 1. Overview

Milestone 07 adds a provider-independent SaaS monetization engine supporting four commercial plans (`Basic $19`, `Professional $49`, `Custom Competitor Monitoring $99`, `Enterprise $299`), integer minor-unit accounting, hosted checkout (`MockPaymentProvider` + `StripePaymentProvider`), signed webhook ingestion, central feature entitlements with Redis caching, atomic database-locked usage reservations, subscription lifecycle management, revenue analytics (MRR/ARR/ARPA/Churn/Collections), and strict PostgreSQL RLS isolation.

---

## 2. Architecture & Workflow Diagrams (17 Core Flows)

### 2.1 Customer Subscription Checkout
```mermaid
flowchart LR
    UI["Pricing / Billing UI"] --> API["POST /api/v1/billing/checkout"]
    API --> PLAN["Resolve Authoritative PlanPrice (Minor Units)"]
    PLAN --> CUST["Get/Create BillingCustomer"]
    CUST --> PROV["PaymentProvider.create_checkout_session()"]
    PROV --> URL["Redirect to Hosted Checkout URL"]
```

### 2.2 Payment Webhook Processing
```mermaid
flowchart TD
    WH["POST /api/v1/billing/webhooks/{provider}"] --> SIG["Verify Cryptographic Signature"]
    SIG --> ENV["Validate BILLING_MODE (test/live)"]
    ENV --> DEDUP["Unique (provider, provider_event_id)"]
    DEDUP --> APPLY["Apply Normalized Event under Tenant RLS"]
    APPLY --> CACHE["Invalidate Redis Entitlement Cache"]
```

### 2.3 Subscription Activation
```mermaid
flowchart LR
    EVT["checkout.session.completed"] --> SUB["Activate Subscription + Period"]
    SUB --> HIST["Append SubscriptionHistory (+MRR)"]
    HIST --> NOTIF["Notify Billing Contact"]
```

### 2.4 Central Entitlement Resolution
```mermaid
flowchart TD
    REQ["Protected API / Worker"] --> CACHE{"Redis Cache Hit?"}
    CACHE -->|Yes| ENT["ResolvedEntitlements"]
    CACHE -->|No| DB["Load Subscription + PlanVersion + Active Overrides"]
    DB --> CEIL["Enforce Platform Ceilings (<=10 total, <=5 auto)"]
    CEIL --> ENT
```

### 2.5 Atomic Usage Reservation Lifecycle
```mermaid
flowchart LR
    START["Before Expensive Job"] --> LOCK["SELECT FOR UPDATE UsageCounter"]
    LOCK --> CHK{"used + reserved + qty <= limit?"}
    CHK -->|No| ERR["429 USAGE_LIMIT_REACHED"]
    CHK -->|Yes| RES["Insert UsageReservation (reserved)"]
    RES -->|Success| COM["commit_usage() -> UsageEvent"]
    RES -->|Fail/Cancel| REL["release_usage()"]
```

### 2.6 Competitor Limit Enforcement
```mermaid
flowchart LR
    ADD["Manual / AI Competitor Add"] --> CAP["get_workspace_competitor_capacity()"]
    CAP --> MIN["min(plan_limit, platform_max)"]
    MIN -->|Full| BLK["Reject Addition"]
```

### 2.7 Intelligence Quota Enforcement
```mermaid
flowchart LR
    RUN["POST /api/v1/intelligence/runs"] --> RES["reserve_usage(on_demand_analysis)"]
    RES --> COM["commit_usage() -> Execute M05 Run"]
```

### 2.8 Report Quota Enforcement
```mermaid
flowchart LR
    REP["POST /api/v1/reports"] --> RES["reserve_usage(reports_generated)"]
    RES --> COM["commit_usage() -> Queue M06 Report"]
```

### 2.9 Subscription Upgrade
```mermaid
flowchart LR
    PREV["POST /change-preview"] --> CONF["Customer Confirmation (confirm=true)"]
    CONF --> UPD["Provider.update_subscription(proration=True)"]
    UPD --> INV["Immediate Entitlement Upgrade + Cache Invalidation"]
```

### 2.10 Subscription Downgrade & Over-Limit Handling
```mermaid
flowchart LR
    PREV["POST /change-preview"] --> OVER["Detect Excess Competitors/Resources"]
    OVER --> SCHED["Schedule pending_downgrade_plan_id at Period End (Never Delete Data)"]
```

### 2.11 Failed Payment Recovery & Grace Period
```mermaid
flowchart LR
    FAIL["invoice.payment_failed"] --> PD["Set past_due + grace_period_end (+3d)"]
    PD --> EMAIL["Send Billing Portal Link"]
    EMAIL --> REC["invoice.paid -> Restore active"]
```

### 2.12 Subscription Cancellation & Reactivation
```mermaid
flowchart LR
    CAN["POST /subscription/cancel"] --> SCH["cancellation_scheduled (Valid Through Period End)"]
    SCH -->|Before Period End| REA["POST /subscription/reactivate -> active"]
    SCH -->|Period Ends| END["cancelled (Data Preserved)"]
```

### 2.13 Free Trial Conversion
```mermaid
flowchart LR
    TR["POST /trial/start (when BILLING_TRIAL_ENABLED=true)"] --> LIM["Apply Trial Limits (7d)"]
    LIM --> CHK["Checkout Paid Plan -> Preserve Workspace & Data"]
```

### 2.14 Invoice Synchronization
```mermaid
flowchart LR
    INV["invoice.paid Webhook"] --> UPS["Upsert invoices (Minor Units) + payments"]
    UPS --> UI["GET /api/v1/billing/invoices"]
```

### 2.15 Billing Reconciliation
```mermaid
flowchart LR
    REC["Retrieve Provider Subscription"] --> CMP["Compare Internal normalized_status & Period"]
    CMP --> FIX["Repair Drift + Invalidate Entitlement Cache"]
```

### 2.16 Deterministic Revenue Analytics
```mermaid
flowchart LR
    SUB["Active Subscriptions (PlanPrice Minor Units)"] --> MRR["MRR + ARR (x12) + ARPA"]
    PAY["Payments Ledger"] --> CASH["Gross Collected - Refunds = Net Collected"]
    HIST["SubscriptionHistory"] --> MOV["New / Expansion / Churned MRR"]
```

### 2.17 Multi-Tenant Billing Authorization (PostgreSQL RLS)
```mermaid
erDiagram
    ORGANIZATIONS ||--o{ BILLING_CUSTOMERS : owns
    ORGANIZATIONS ||--o{ CHECKOUT_SESSIONS : owns
    ORGANIZATIONS ||--o{ SUBSCRIPTIONS : owns
    SUBSCRIPTIONS ||--o{ SUBSCRIPTION_HISTORY : logs
    ORGANIZATIONS ||--o{ USAGE_COUNTERS : meters
    ORGANIZATIONS ||--o{ INVOICES : receives
    ORGANIZATIONS ||--o{ PAYMENTS : records
```
