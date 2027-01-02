# Milestone 08 — Gemini API Production Readiness (`M08.10`)

> **Status:** Completed and unit-tested (`gemini_service.py` cost estimation + daily/monthly/org budget guardrails); live `gemini-3.5-flash-lite` previously verified in M05/M06.

---

## 1. Central Gemini Architecture
- **Provider:** Google Gemini API only (`google-genai` official SDK). No OpenAI/Anthropic dependencies.
- **Model:** `GEMINI_MODEL=gemini-3.5-flash-lite` (single configurable model across M03E discovery, M05 intelligence, and M06 report synthesis).

```mermaid
flowchart LR
  Svc["M03E / M05 / M06 Service"] --> Guard["check_budget_guardrails() (Daily/Monthly/Org USD Caps)"]
  Guard -->|"Within budget"| Call["GeminiService._invoke_model() (Timeout + Bounded Retries)"]
  Guard -->|"Exceeded"| Block["GeminiServiceError(gemini_*_budget_exceeded)"]
  Call -->|"Success"| Log["AIUsageLog (tokens + deterministic estimated_cost_usd)"]
```

---

## 2. Implemented Production Cost & Reliability Controls
| Control | Environment Variable | Default | Behavior |
|---|---|---|---|
| **Daily Global Cap** | `GEMINI_DAILY_BUDGET_USD` | `$10.00` | Blocks new Gemini calls once daily estimated spend reaches cap. |
| **Monthly Global Cap** | `GEMINI_MONTHLY_BUDGET_USD` | `$200.00` | Prevents runaway monthly billing. |
| **Per-Org Daily Cap** | `GEMINI_ORG_DAILY_BUDGET_USD` | `$2.00` | Prevents noisy-neighbor tenant spend spikes. |
| **Deterministic Pricing** | `GEMINI_INPUT_PRICE_PER_1M_USD` / `GEMINI_OUTPUT_PRICE_PER_1M_USD` | `$0.075` / `$0.30` | Calculates `AIUsageLog.estimated_cost_usd` deterministically in Python (`Decimal`). |
| **Concurrency & Tokens** | `GEMINI_MAX_CONCURRENT_REQUESTS`, `GEMINI_MAX_INPUT_TOKENS`, `GEMINI_MAX_OUTPUT_TOKENS` | `5`, `32000`, `8192` | Bounds request size and throughput. |
| **Error Classification** | `GEMINI_MAX_RETRIES=2`, `GEMINI_REQUEST_TIMEOUT_SECONDS=90` | Non-retryable on 401/403/400/404 | Only transient 429/5xx/timeouts are retried. |
| **Secret Hygiene** | `redact_secrets()` in `logging.py` | Active | Strips `AIza...` keys from all structured logs. |
