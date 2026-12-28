# SignalIntel — Roles and Permissions (Milestone 02)

## 1. Platform Roles
- `user`: Standard platform account (always assigned by public registration; cannot be overridden via request input).
- `super_admin`: Internal platform operator (reserved for future admin workflows; never assignable via public APIs or organization membership endpoints).

---

## 2. Organization Roles & Permission Matrix

Access is **denied by default** (`app/core/permissions.py`).

| Permission | Owner | Admin | Reviewer | Member | Notes |
| --- | :---: | :---: | :---: | :---: | --- |
| `organization.read` | Yes | Yes | Yes | Yes | View workspace details |
| `organization.update` | Yes | Yes | No | No | Update workspace name/region/currency |
| `organization.transfer_ownership` | Yes | No | No | No | Requires current password confirmation |
| `members.read` | Yes | Yes | Yes | Yes | View active members & invitations |
| `members.invite` | Yes | Yes | No | No | Invite new members (subject to role caps) |
| `members.update_role` | Yes | Yes | No | No | Update lower-privileged member roles |
| `members.remove` | Yes | Yes | No | No | Remove lower-privileged members |
| `invitations.revoke` | Yes | Yes | No | No | Revoke pending invitations |
| `intelligence.read` | Yes | Yes | Yes | Yes | Reserved for Milestone 03+ |
| `intelligence.review` | Yes | Yes | Yes | No | Reserved for Milestone 05+ |
| `reports.read` | Yes | Yes | Yes | Yes | Reserved for Milestone 06+ |
| `billing.manage` | Yes | No | No | No | Reserved for Milestone 07+ |

---

## 3. Role Assignment & Anti-Escalation Rules
- **Owner role** can **never** be assigned through invitations (`CK role <> 'owner'`) or `PATCH /members/{member_id}`. Ownership changes must go through `POST /organizations/{id}/transfer-ownership`.
- **Owners** can invite/assign `admin`, `reviewer`, and `member`, and manage any non-owner member.
- **Admins** can invite/assign `reviewer` and `member` only. Admins **cannot** invite or promote to `admin` or `owner`, and **cannot** modify or remove the `owner` or another `admin`.
- **Reviewers** and **Members** have no team-management mutation permissions.
- Users cannot modify their own role via `PATCH /members/{member_id}`.

---

## 4. Reusing RBAC in Future Milestones (M03–M08)
```python
from typing import Annotated
from fastapi import Depends
from app.api.dependencies.permissions import require_path_permission
from app.api.dependencies.tenant import TenantContext
from app.core.permissions import Permission

@router.get("/organizations/{organization_id}/competitors")
async def list_competitors(
    tenant: Annotated[TenantContext, Depends(require_path_permission(Permission.INTELLIGENCE_READ))],
):
    # tenant.organization_id is verified and PostgreSQL RLS is already bound
    ...
```
