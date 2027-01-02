# Milestone 08 — Data Collection & Source Reliability (`M08.21`)

> **Status:** Completed and verified locally (M04 adapters + live Paula's Choice & CeraVe observations + source governance).

---

## 1. Source Governance & Reliability Rules
- **Explicit Approval Required:** Adding a competitor never auto-authorizes recurring collection (`SOURCE_APPROVAL_REQUIRED=true`); every source passes through `source_policies` review (`SOURCE_POLICY_REVIEW_VALIDITY_DAYS=90`).
- **SSRF & Ethical Collection:** `url_safety.py` blocks private IPs, localhost, and metadata endpoints; adapters respect `robots.txt`, rate limits (`COLLECTION_DOMAIN_MIN_INTERVAL_SECONDS=1.0`), timeouts (`30s`), and max page caps (`COLLECTION_MAX_PAGES_PER_SOURCE=50`), and never bypass CAPTCHAs or authentication.
- **No Fabricated Zeros or Stale Truth:** Every normalized observation, product snapshot, and price snapshot stores `observed_at`, `source_url`, `content_hash`, and `data_quality_status`. Missing data is represented as `unknown`/`insufficient_evidence`, never `0`.
- **Freshness Labels:** Dashboard and reports display last-checked timestamps, observation dates, confidence scores, and evidence citations.
