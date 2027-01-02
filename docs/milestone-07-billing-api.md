# SignalIntel — Milestone 07: Billing, Entitlements & Admin API Reference

## Customer & Public Endpoints (`/api/v1/billing`)

| Method | Path | Permission | Description |
|---|---|---|---|
| `GET` | `/api/v1/billing/plans` | Public | Published commercial plans & minor-unit prices |
| `GET` | `/api/v1/billing/plans/{plan_code}` | Public | Single plan detail |
| `GET` | `/api/v1/billing/subscription` | `billing.read` | Current subscription & resolved entitlements |
| `GET` | `/api/v1/billing/subscription/history` | `billing.read` | Subscription lifecycle audit trail |
| `POST` | `/api/v1/billing/subscription/change-preview` | `billing.manage` | Preview upgrade/downgrade price & over-limit impact |
| `POST` | `/api/v1/billing/subscription/change-plan` | `billing.manage` | Apply confirmed upgrade or schedule downgrade |
| `POST` | `/api/v1/billing/subscription/cancel` | `billing.manage` | Schedule period-end cancellation or cancel immediately |
| `POST` | `/api/v1/billing/subscription/reactivate` | `billing.manage` | Reactivate scheduled cancellation |
| `POST` | `/api/v1/billing/checkout` | `billing.manage` | Create hosted checkout session (authoritative backend price) |
| `GET` | `/api/v1/billing/checkout/{checkout_id}` | `billing.read` | Inspect checkout status |
| `GET` | `/api/v1/billing/entitlements` | `billing.read` | Normalized feature flags & numeric limits |
| `GET` | `/api/v1/billing/entitlements/{feature_key}` | `billing.read` | Single feature check |
| `GET` | `/api/v1/billing/usage` | `billing.read` | Live resource counts, periodic quotas & Gemini token usage |
| `GET` | `/api/v1/billing/usage/history` | `billing.read` | Recent immutable metered usage events |
| `GET` | `/api/v1/billing/usage/{metric}` | `billing.read` | Single metric usage detail |
| `GET` | `/api/v1/billing/invoices` | `billing.read` | Synchronized provider invoices |
| `GET` | `/api/v1/billing/invoices/{invoice_id}` | `billing.read` | Single invoice |
| `GET` | `/api/v1/billing/payments` | `billing.read` | Payment, refund & dispute history |
| `POST` | `/api/v1/billing/portal` | `billing.manage` | Create hosted customer billing portal session |
| `GET` | `/api/v1/billing/trial` | `billing.read` | Trial policy & eligibility |
| `POST` | `/api/v1/billing/trial/start` | `billing.manage` | Start free trial when `BILLING_TRIAL_ENABLED=true` |
| `POST` | `/api/v1/billing/webhooks/{provider}` | Signed Header | Receive & verify signed provider webhooks |

## Platform Admin Endpoints (`/api/v1/admin/billing`)
Requires `super_admin` platform permissions (`platform.billing.view`, `platform.billing.manage`, `platform.plans.manage`, `platform.finance.manage`):
- `GET /overview`, `GET /analytics/revenue`, `GET /analytics/subscriptions`, `GET /analytics/churn`
- `GET /subscriptions`, `GET /payments`, `GET /webhooks`
- `GET /plans`, `POST /plans`, `PATCH /plans/{plan_id}`, `POST /plans/{plan_id}/versions`
- `POST /overrides` (audited entitlement override without modifying financial records)
