# Milestone 08 — Subscription & Payment Production Readiness (`M08.20`)

> **Status:** **Paddle Sandbox** live-verified (`txn_01mbajdw1ne0g57cp2vkrma7z9`, 4 monthly plans synced); **Live Production Billing** is `Blocked` / `Requires owner approval` until HTTPS domain + Paddle Live KYC + Payoneer payout verification.

---

## 1. Verified Payment Architecture (Bangladesh + Payoneer Compatible)
Because Stripe is unavailable for Bangladesh-based entities without foreign incorporation, SignalIntel uses **Paddle Billing** (Merchant of Record) as its primary production payment provider, with direct payouts to the owner's **Payoneer USD** account.

```mermaid
sequenceDiagram
  participant U as Workspace Owner
  participant API as SignalIntel FastAPI (Vercel)
  participant P as Paddle Billing (MoR)

  U->>API: POST /api/v1/billing/checkout (plan_code, monthly)
  API->>P: POST /transactions (customer_id, price_id, custom_data)
  P-->>API: txn_... + hosted checkout URL
  API-->>U: Redirect to Paddle Checkout
  U->>P: Completes payment (Card / PayPal)
  P->>API: POST /api/v1/billing/webhooks/paddle (Paddle-Signature HMAC)
  API->>API: Verify HMAC -> Idempotent webhook_events -> Activate Subscription & Entitlements
```

---

## 2. Live Billing Activation Gate
Keep `BILLING_MODE=test` (or `BILLING_ENABLED=false` in production) until **all** items below are complete:
- [ ] Custom HTTPS domain live on Vercel (`www.signalintel.com` + `api.signalintel.com`).
- [ ] Terms of Service, Privacy Policy, and Refund/Cancellation Policy published on frontend.
- [ ] Paddle Live account KYC + website domain approved.
- [ ] Payoneer USD receiving account connected in Paddle Live Payout Settings.
- [ ] Live Paddle recurring monthly prices created and synced into production `plan_prices`.
- [ ] Live Paddle webhook configured for `https://api.signalintel.com/api/v1/billing/webhooks/paddle`.
- [ ] Explicit owner sign-off to switch `BILLING_MODE=live` and `BILLING_ENABLED=true`.
