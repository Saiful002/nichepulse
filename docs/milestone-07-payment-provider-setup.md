# SignalIntel — Milestone 07: Payment Provider Setup & Subscription Policies

## 1. Sandbox vs. Production Configuration

```env
BILLING_ENABLED=false
BILLING_PROVIDER=mock
BILLING_MODE=test
STRIPE_SECRET_KEY=
STRIPE_PUBLISHABLE_KEY=
STRIPE_WEBHOOK_SECRET=
BILLING_TRIAL_ENABLED=false
BILLING_GRACE_PERIOD_DAYS=3
```

- **Local Development & Automated Tests:** Uses `BILLING_PROVIDER=mock` and `BILLING_MODE=test` with HMAC-SHA256 signed webhooks (`X-Mock-Signature`).
- **Production Safety Guard:** `Settings.validate_production_security()` blocks application startup if `APP_ENV=production` with `BILLING_ENABLED=true` and `BILLING_PROVIDER=mock`.
- **Stripe Sandbox Testing (Windows PowerShell):**
  1. Set `BILLING_PROVIDER=stripe`, `BILLING_MODE=test`, and test keys `sk_test_...` / `whsec_...` in `.env`.
  2. Forward webhooks locally: `stripe listen --forward-to http://localhost:8000/api/v1/billing/webhooks/stripe`.
- **Paddle Billing + Payoneer Payouts (Recommended for Bangladesh):**
  1. Create a free Paddle Sandbox account at `https://sandbox-vendors.paddle.com` (and live account at `https://vendors.paddle.com` when your production domain is live).
  2. Connect your **Payoneer USD** account inside Paddle's **Payout Settings** so USD subscription revenue settles directly to Payoneer.
  3. Create 4 monthly recurring prices (`$19`, `$49`, `$99`, `$299`) in Paddle Catalog and map their `pri_...` IDs in `plan_prices`.
  4. Configure `.env`:
     ```env
     BILLING_ENABLED=true
     BILLING_PROVIDER=paddle
     BILLING_MODE=test
     PADDLE_API_KEY=pdl_sdbx_apikey_...
     PADDLE_CLIENT_TOKEN=test_...
     PADDLE_WEBHOOK_SECRET=pdl_ntfset_...
     ```
  5. Point Paddle Notification webhook destination to `POST /api/v1/billing/webhooks/paddle`.

## 2. Merchant Eligibility & Production Activation Checklist (Currently BLOCKED)

Live payments MUST remain disabled until:
- [ ] Legal business entity & supported merchant country confirmed with Stripe or Merchant of Record.
- [ ] Settlement bank account & KYC/identity verification completed.
- [ ] Live products & prices mapped in `plan_prices` (`environment=live`).
- [ ] Legal policies approved (Terms of Service, Privacy Policy, Subscription, Refund & Cancellation Policies).
- [ ] Tax registration & collection rules configured in the provider.

## 3. Initial Subscription Policies (Technical Defaults — Awaiting Business Approval)

- **Pricing (Minor Units):** Basic `$19` (`1900`), Professional `$49` (`4900`), Custom `$99` (`9900`), Enterprise `$299` (`29900`).
- **Upgrades:** Applied immediately with proration; downgrades scheduled for period end without deleting customer data.
- **Over-Limit Downgrades:** Excess competitors/resources are preserved and paused (never deleted); adding new resources is blocked until within limit.
- **Failed Payments:** Transition to `past_due` with configurable 3-day grace period (`BILLING_GRACE_PERIOD_DAYS=3`) and billing portal recovery link.
- **Historical Data:** Preserved on cancellation/expiration according to retention policy.
