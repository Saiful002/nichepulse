# Milestone 08 — Production Domain & DNS Setup (`M08.16`)

> **Status:** `Requires external configuration` & `Requires owner approval` (domain ownership and DNS access are external to this workspace).

---

## 1. Target Domain Architecture
Until the owner connects a verified custom domain, Vercel provides HTTPS deployment domains (`https://<project>.vercel.app`) automatically.

Once a custom domain (e.g., `signalintel.com`) is purchased and verified:
- **Frontend Canonical Host:** `https://www.signalintel.com` (apex `signalintel.com` redirects 308 -> `www.signalintel.com`).
- **Backend API Host:** `https://api.signalintel.com` (also reachable via Next.js same-origin rewrite `https://www.signalintel.com/api/*`).

---

## 2. Exact DNS Records (Configure After Adding Domains in Vercel)
| Host / Name | Record Type | Target Value | Purpose |
|---|---|---|---|
| `@` (`signalintel.com`) | `A` | `76.76.21.21` (or exact Vercel-assigned IP) | Apex redirect to `www.signalintel.com` |
| `www` | `CNAME` | `cname.vercel-dns.com` | SignalIntel Frontend (`signalintel-web`) |
| `api` | `CNAME` | `cname.vercel-dns.com` | SignalIntel Backend (`signalintel-api`) |
| Resend DKIM/SPF | `TXT` / `MX` | Provided by Resend Domain Verification | Verified email deliverability (`noreply@signalintel.com`) |

---

## 3. Post-DNS Environment Updates
1. Update `FRONTEND_URL=https://www.signalintel.com`, `BACKEND_URL=https://api.signalintel.com`, `ALLOWED_ORIGINS=https://www.signalintel.com`.
2. Update Google OAuth & GitHub OAuth Authorized Redirect URIs to `https://www.signalintel.com/api/v1/auth/oauth/{provider}/callback`.
3. Update Paddle Live Default Payment Link & Webhook URL (`https://api.signalintel.com/api/v1/billing/webhooks/paddle`).
4. Verify SSL/TLS certificate issuance and `Strict-Transport-Security` header.
