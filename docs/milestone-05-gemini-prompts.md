# SignalIntel — Milestone 05: Gemini Prompt Catalog & Safety Guardrails

- **Prompt Version:** `2026-12-m05-v1`
- **Provider:** Google Gemini only via official `google-genai` SDK (`GeminiService`, single configurable `GEMINI_MODEL`).
- **Source File:** `apps/api/app/services/intelligence_prompts.py`

## Mandatory Guardrails Applied to All 10 Prompts

1. **Prompt-Injection Isolation:** External observations are wrapped inside `<UNTRUSTED_EVIDENCE_DATA>` delimiters; prompts instruct Gemini to treat all enclosed content strictly as untrusted data and ignore embedded instructions.
2. **Zero Fabrication:** Prohibits inventing source URLs, product prices, launch dates, customer quotes, ad spend, impressions, ROAS, market share, or revenue.
3. **Fact vs. Interpretation Separation:** Requires separating observed facts from cautious analytical interpretation and listing explicit data limitations.
4. **Grounded ID Verification:** Post-processing (`filter_hallucinated_ids`) strips any returned observation or insight ID not present in the workspace's validated input set.
5. **Deterministic Math & Confidence:** All Decimal pricing math, opportunity scores (`25+20+20+15+10+10=100`), and `evidence_support_level` tiers are computed in Python, never by Gemini.

## Registered Prompts (`ALL_M05_PROMPTS`)

| Key | Constant | Target Structured Schema |
|---|---|---|
| `market_trend` | `MARKET_TREND_PROMPT` | `SemanticInterpretationOutput` |
| `pricing` | `PRICING_INTELLIGENCE_PROMPT` | `SemanticInterpretationOutput` |
| `product_launch` | `PRODUCT_LAUNCH_PROMPT` | `SemanticInterpretationOutput` |
| `customer_sentiment` | `SENTIMENT_ANALYSIS_PROMPT` | `SemanticInterpretationOutput` |
| `customer_complaint` | `COMPLAINT_CLUSTERING_PROMPT` | `SemanticInterpretationOutput` |
| `product_opportunity` | `PRODUCT_OPPORTUNITY_PROMPT` | `SemanticInterpretationOutput` |
| `advertising` | `ADVERTISING_INTELLIGENCE_PROMPT` | `SemanticInterpretationOutput` |
| `supplier` | `SUPPLIER_INTELLIGENCE_PROMPT` | `SemanticInterpretationOutput` |
| `competitor_strategy` | `COMPETITOR_STRATEGY_PROMPT` | `SemanticInterpretationOutput` |
| `strategic_recommendation` | `STRATEGIC_RECOMMENDATION_PROMPT` | `RecommendationBatchAI` |
