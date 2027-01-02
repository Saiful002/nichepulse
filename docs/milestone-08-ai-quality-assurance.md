# Milestone 08 — AI Intelligence Quality Assurance (`M08.22`)

> **Status:** Completed and verified locally (M03E, M05, M06 live Gemini `gemini-3.5-flash-lite` runs + deterministic unit tests).

---

## 1. Evidence-Backed Intelligence Guarantees
- **Deterministic First, AI Second:** All price deltas, averages, counts, rankings, and opportunity scores are calculated deterministically in Python before Gemini semantic interpretation.
- **Traceable Evidence:** Every `IntelligenceInsight`, `MarketTrend`, `ProductOpportunity`, and `StrategicRecommendation` links to Milestone 04 observations via `insight_evidence` with source URL, observation date, and confidence score.
- **Insufficient Evidence Handling:** When review or observation sample sizes fall below thresholds (`INTELLIGENCE_MIN_REVIEW_SAMPLE_SIZE=10`, `INTELLIGENCE_MIN_TREND_OBSERVATIONS=5`), analyzers emit explicit limitations instead of fabricated claims.

---

## 2. Prompt Injection & Output Safety Safeguards
- **Untrusted Web Data Isolation:** External webpage text extracted by M03E/M04 is sanitized (`BeautifulSoup` text extraction, bounded length) and passed strictly inside structured user-data sections — never concatenated into system instructions.
- **Strict Pydantic Schema Validation:** All structured Gemini outputs are validated against Pydantic v2 models; malformed or empty responses fail safely and are logged in `AIUsageLog`.
- **Budget Guardrails:** `GeminiService.check_budget_guardrails()` enforces daily, monthly, and per-org USD caps.
