# SignalIntel — Milestone 07 Preflight Audit & Monetization Strategy

**Date:** 2027-01-02  
**Scope:** Subscription, Billing & SaaS Monetization Engine (`M07.01`–`M07.172`)  
**Brand:** SignalIntel (*"Turn Market Signals Into Business Intelligence."*)

---

## 1. Existing System Audit (M07.01–M07.02)

- **Baseline Health:** Milestones 01–06 fully implemented, 70/70 Pytest tests passing (including real PostgreSQL RLS across all M02–M06 tables), Alembic at `0014_m06_rls_and_grants (head)`, 11 live Docker containers, `0` TypeScript files.
- **Reusable Infrastructure:**
  - Auth, Organizations, Workspaces, RBAC (`Permission.BILLING_MANAGE`, `PlatformPermission`), Audit Logs (`record_audit_event`).
  - Milestone 06 `report_entitlement_service.py` (declarative plan preview) -> superseded and unified by Milestone 07's authoritative database-backed `entitlement_service.py`.
  - Milestone 03E/05/06 `AIUsageLog` (Gemini token tracking), `EmailService` (Mailpit/Gmail/Resend/console), durable Redis `BRPOPLPUSH` worker architecture.
- **New Dependency:** Official `stripe` Python SDK (`stripe>=11.0.0,<13.0.0`) for `StripeProvider` alongside `MockProvider` for local dev & automated sandbox testing.

## 2. Merchant Eligibility & Live Payment Readiness (M07.03)

- **Current Status:** **Live payment activation is BLOCKED** pending legal business entity verification, supported merchant country confirmation, settlement bank account setup, tax registration review, and production Stripe/MoR credentials.
- **Safe Default:** `BILLING_ENABLED=false`, `BILLING_PROVIDER=mock`, `BILLING_MODE=test`.
- **Production Safety Guardrail:** `Settings.validate_production_security()` explicitly raises a `ValueError` if `APP_ENV=production` and `BILLING_ENABLED=true` with `BILLING_PROVIDER=mock`.
- **Provider Abstraction:** `PaymentProvider` interface (`providers/base.py`) isolates Stripe specifics inside `StripeProvider`, enabling seamless future adoption of a Merchant of Record (e.g., Paddle / Lemon Squeezy) if Stripe is unsupported for the owner's legal entity.

## 3. Existing Workspace Migration Strategy (M07.04)

- Existing development workspaces (including `Test Workspace` owned by `saifulkabirchowdhury@gmail.com`) are **never** automatically charged or converted into paid subscriptions.
- When `BILLING_ENABLED=false` (local development/test default), organizations without an active subscription resolve cleanly to `development_unlimited` entitlements so existing M01–M06 workflows and tests continue working seamlessly.
- When an organization activates a real/sandbox subscription (or when `BILLING_ENABLED=true` in production), strict plan entitlements, atomic usage quotas, and subscription status checks (`active`, `trialing`, `past_due` within grace period) are enforced server-side.
