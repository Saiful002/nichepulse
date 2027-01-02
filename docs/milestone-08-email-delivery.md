# Milestone 08 — Email & Notification Production Setup (`M08.23`)

> **Status:** Provider-independent `email_service.py` verified locally (Gmail SMTP + Mailpit + Resend adapter); production domain DNS (`SPF/DKIM/DMARC`) `Requires external configuration`.

---

## 1. Production Email Provider Strategy
- **Local Development:** Gmail SMTP (`EMAIL_PROVIDER=gmail`) or Mailpit (`EMAIL_PROVIDER=mailpit`).
- **Vercel Production (Recommended):** **Resend** (`EMAIL_PROVIDER=resend`, `RESEND_API_KEY`, `EMAIL_FROM=SignalIntel <noreply@signalintel.com>`). Resend uses HTTPS APIs rather than outbound SMTP ports, which works cleanly on Vercel Functions.

---

## 2. Domain Authentication Checklist (Before Production Launch)
- [ ] Add custom sending domain in Resend Dashboard.
- [ ] Publish **SPF** (`TXT`), **DKIM** (`TXT`), and **DMARC** (`TXT`, `p=quarantine` or `p=reject`) records in DNS.
- [ ] Verify domain status = `Verified` in Resend.
- [ ] Configure bounce/complaint monitoring in Resend.
- [ ] Test all transactional templates against an internal owner inbox (never bulk-email real customers):
  - Verification email, password reset, workspace invitation, weekly/monthly intelligence report delivery, subscription confirmation, payment failure, and renewal notices.
