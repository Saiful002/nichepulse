# SignalIntel — Authentication & Multi-Tenancy API Reference

All routes are mounted under `/api/v1` and documented live in Swagger UI at `http://localhost:8000/docs`.

### Cookie & CSRF Requirements
- Authenticated browser requests carry `HttpOnly` cookies (`np_access_token`, `np_refresh_token`).
- State-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`) with auth cookies must include header `X-CSRF-Token` matching cookie `np_csrf_token`, and a permitted `Origin` in `ALLOWED_ORIGINS`.
- Error responses follow the standard Milestone 01 envelope:
  ```json
  {"success": false, "error": {"code": "...", "message": "...", "request_id": "..."}}
  ```

---

## 1. Authentication Endpoints

| Method | Endpoint | Auth | Rate Limited | Description |
| --- | --- | --- | --- | --- |
| `POST` | `/api/v1/auth/register` | Public | Yes | Register regular user (`full_name`, `email`, `password` >= 15 chars). Returns `201` generic message. |
| `POST` | `/api/v1/auth/verify-email` | Public | No | Consume single-use verification `{token}` (`200` / `400`). |
| `POST` | `/api/v1/auth/resend-verification` | Public | Yes | Non-enumerating resend (`{email}`) (`200` / `429`). |
| `POST` | `/api/v1/auth/login` | Public | Yes | Verify Argon2id password, require verified active account, issue HttpOnly cookies (`200` / `401` / `403` / `429`). |
| `POST` | `/api/v1/auth/refresh` | Refresh Cookie + CSRF | Yes | Atomically rotate refresh token; replay revokes entire token family (`200` / `401` / `429`). |
| `POST` | `/api/v1/auth/logout` | Auth Cookie + CSRF | No | Revoke current session and clear cookies (`200`). |
| `POST` | `/api/v1/auth/logout-all` | Auth Cookie + CSRF | No | Revoke all active user sessions and clear cookies (`200`). |
| `GET` | `/api/v1/auth/me` | Auth Cookie | No | Return authenticated user profile and active memberships (`200` / `401`). |
| `POST` | `/api/v1/auth/forgot-password` | Public | Yes | Non-enumerating password reset request (`200` / `429`). |
| `POST` | `/api/v1/auth/reset-password` | Public | No | Consume single-use `{token, new_password}`, revoke all sessions (`200` / `400`). |
| `POST` | `/api/v1/auth/change-password` | Auth Cookie + CSRF | No | Verify `current_password`, update password, revoke all sessions (`200` / `401`). |
| `GET` | `/api/v1/auth/sessions` | Auth Cookie | No | List active sessions for the authenticated user (`200`). |
| `DELETE` | `/api/v1/auth/sessions/{session_id}` | Auth Cookie + CSRF | No | Revoke a specific session owned by the user (`204` / `404`). |

---

## 2. User Profile Endpoints

| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/users/me` | Auth Cookie | Return safe profile fields and active memberships (`200`). |
| `PATCH` | `/api/v1/users/me` | Auth Cookie + CSRF | Update `full_name` and/or `avatar_url`; extra/privileged fields rejected (`422`). |

---

## 3. Organization Endpoints

| Method | Endpoint | Permission | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/organizations` | Verified user | Create workspace (`name`, `country_code`, `timezone`, `default_currency`) and assign creator as `owner` (`201`). |
| `GET` | `/api/v1/organizations` | Verified user | List active organizations where user has active membership (`200`). |
| `GET` | `/api/v1/organizations/current` | `organization.read` (`X-Organization-ID`) | Return current organization resolved from header (`200`). |
| `POST` | `/api/v1/organizations/switch` | Verified user | Verify membership in `{organization_id}` and return workspace context (`200` / `403`). |
| `GET` | `/api/v1/organizations/{organization_id}` | `organization.read` | Return organization details and active member count (`200` / `403`). |
| `PATCH` | `/api/v1/organizations/{organization_id}` | `organization.update` | Update workspace name, country, timezone, or currency (`200` / `403`). |
| `POST` | `/api/v1/organizations/{organization_id}/transfer-ownership` | `organization.transfer_ownership` | Atomically transfer ownership to `{target_user_id}` after verifying `current_password` (`200` / `401` / `403`). |

---

## 4. Team Members & Invitations Endpoints

| Method | Endpoint | Permission | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/organizations/{organization_id}/members` | `members.read` | List active organization members (`200`). |
| `PATCH` | `/api/v1/organizations/{organization_id}/members/{member_id}` | `members.update_role` | Update member role with anti-escalation rules (`200` / `403` / `404`). |
| `DELETE` | `/api/v1/organizations/{organization_id}/members/{member_id}` | `members.remove` | Remove non-owner member immediately (`204` / `403` / `404`). |
| `POST` | `/api/v1/organizations/{organization_id}/invitations` | `members.invite` (Rate-limited) | Create hashed invitation (`email`, `role != owner`) and send email (`201` / `403` / `409`). |
| `GET` | `/api/v1/organizations/{organization_id}/invitations` | `members.read` | List organization invitations (`200`). |
| `DELETE` | `/api/v1/organizations/{organization_id}/invitations/{invitation_id}` | `invitations.revoke` | Revoke a pending invitation (`204` / `400` / `404`). |
| `POST` | `/api/v1/invitations/accept` | Verified user + CSRF | Atomically accept `{token}` matching the authenticated user's verified email (`200` / `400` / `403`). |
