# SignalIntel — Authentication Architecture (Milestone 02)

## 1. Design Overview

SignalIntel uses cookie-based browser authentication backed by server-side session state, short-lived JWT access tokens, and rotating opaque refresh tokens. No tokens are ever stored in `localStorage` or `sessionStorage`.

- **Password Hashing:** Argon2id (`argon2-cffi`, `time_cost=3`, `memory_cost=65536`, `parallelism=2`). Minimum 15 characters, supports up to 256 characters with zero silent truncation, rejects common/weak/email-containing passwords, and supports automatic parameter rehashing on login.
- **Access Token:** Short-lived JWT (`15m` default) stored in `HttpOnly` cookie `np_access_token`. Claims: `sub`, `sid`, `iss`, `aud`, `iat`, `exp`, `jti`. Permissions are **never** trusted from JWT claims; every request verifies live session status in `auth_sessions` and live membership in `organization_members`.
- **Refresh Token:** Cryptographically random opaque token (48 bytes) stored in `HttpOnly` cookie `np_refresh_token` (`Path=/api/v1/auth`). Only its SHA-256 hash is stored in `auth_sessions.refresh_token_hash`.
- **Refresh Rotation & Replay Protection:** Each `POST /api/v1/auth/refresh` locks the session row (`FOR UPDATE` on PostgreSQL), marks the old session `revoked_at=now, revocation_reason='rotated'`, and inserts a child session sharing `token_family_id` (capped by `SESSION_ABSOLUTE_EXPIRE_DAYS`). Replaying a previously rotated token immediately revokes the entire `token_family_id` and records an audit event.
- **CSRF & Origin Protection:** State-changing cookie-authenticated requests (`POST`, `PUT`, `PATCH`, `DELETE`) enforce `Origin`/`Referer` allow-listing against `ALLOWED_ORIGINS` and constant-time double-submit validation (`X-CSRF-Token` header == `np_csrf_token` cookie).

---

## 2. Authentication Sequence Diagram

```mermaid
sequenceDiagram
    participant Browser as Next.js Client (Same-Origin /api/*)
    participant API as FastAPI Auth Service
    participant DB as PostgreSQL
    participant Mail as Mailpit / Resend

    Browser->>API: POST /api/v1/auth/register
    API->>DB: Insert user (is_email_verified=false) + hashed verification token
    API->>Mail: Send verification link (/verify-email?token=...)
    API-->>Browser: 201 Generic confirmation

    Browser->>API: POST /api/v1/auth/verify-email {token}
    API->>DB: Atomically consume token + set is_email_verified=true
    API-->>Browser: 200 Verified

    Browser->>API: POST /api/v1/auth/login {email, password}
    API->>DB: Verify Argon2id + create auth_session (hashed refresh token)
    API-->>Browser: 200 + Set-Cookie (np_access_token, np_refresh_token, np_csrf_token)

    Browser->>API: POST /api/v1/auth/refresh (Cookie + X-CSRF-Token)
    API->>DB: Lock session, rotate refresh token, revoke old (replay -> revoke family)
    API-->>Browser: 200 + Fresh cookies
```

---

## 3. Password Recovery & Session Revocation
- `POST /api/v1/auth/forgot-password` always returns a generic `200 OK` response (non-enumerating), revokes prior unused reset tokens, stores a short-lived (`30m`) SHA-256 hashed reset token, and emails a link to `/reset-password?token=...`.
- `POST /api/v1/auth/reset-password` and `POST /api/v1/auth/change-password` enforce the 15+ char password policy, update `password_changed_at`, **revoke all active user sessions**, clear auth cookies, and send a password-changed notification email.
- `POST /api/v1/auth/logout`, `POST /api/v1/auth/logout-all`, and `DELETE /api/v1/auth/sessions/{session_id}` revoke server-side sessions immediately; revoked sessions are rejected by `get_current_auth` on the next request.
