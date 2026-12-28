"""M02.43 — Multi-tenancy, RBAC, invitations, workspace switching, and ownership transfer tests."""

import re

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.constants import CSRF_COOKIE_NAME, CSRF_HEADER_NAME, ORG_ID_HEADER_NAME
from app.db.base import Base
from app.db.session import get_engine
from app.services.email_service import get_email_service

PW = "Multi-Tenant-Skincare-Secret-2026!"


def _csrf(client: TestClient) -> dict[str, str]:
    token = client.cookies.get(CSRF_COOKIE_NAME)
    return {CSRF_HEADER_NAME: token} if token else {}


def _last_token(settings: Settings) -> str:
    last = get_email_service(settings).outbox[-1]
    match = re.search(r"token=([A-Za-z0-9_-]+)", last.text_body)
    assert match
    return match.group(1)


def _make_verified_client(app: FastAPI, settings: Settings, *, email: str, name: str) -> TestClient:
    c = TestClient(app, raise_server_exceptions=False)
    assert (
        c.post(
            "/api/v1/auth/register",
            json={"full_name": name, "email": email, "password": PW},
        ).status_code
        == 201
    )
    tok = _last_token(settings)
    assert c.post("/api/v1/auth/verify-email", json={"token": tok}).status_code == 200
    assert c.post("/api/v1/auth/login", json={"email": email, "password": PW}).status_code == 200
    return c


def test_multitenancy_rbac_invitations_switching_and_ownership_transfer(
    test_app: FastAPI, test_settings: Settings
) -> None:
    Base.metadata.create_all(bind=get_engine())
    get_email_service(test_settings).outbox.clear()

    # Synthetic users A (Owner Org A), B (Owner Org B), C (Member Org A), D (Admin Org A)
    client_a = _make_verified_client(
        test_app, test_settings, email="owner_a@org.com", name="Owner A"
    )
    client_b = _make_verified_client(
        test_app, test_settings, email="owner_b@org.com", name="Owner B"
    )
    client_c = _make_verified_client(
        test_app, test_settings, email="member_c@org.com", name="Member C"
    )
    client_d = _make_verified_client(
        test_app, test_settings, email="admin_d@org.com", name="Admin D"
    )

    # 1. Create Organization A and Organization B
    org_a_res = client_a.post(
        "/api/v1/organizations",
        json={
            "name": "GlowLab A",
            "country_code": "US",
            "timezone": "America/New_York",
            "default_currency": "USD",
        },
        headers=_csrf(client_a),
    )
    assert org_a_res.status_code == 201
    org_a_id = org_a_res.json()["organization"]["id"]

    org_b_res = client_b.post(
        "/api/v1/organizations",
        json={
            "name": "DewDrop B",
            "country_code": "US",
            "timezone": "America/Los_Angeles",
            "default_currency": "USD",
        },
        headers=_csrf(client_b),
    )
    assert org_b_res.status_code == 201
    org_b_id = org_b_res.json()["organization"]["id"]

    # 2. Cross-tenant isolation: User A cannot read, update, or switch into Org B
    assert client_a.get(f"/api/v1/organizations/{org_b_id}").status_code == 403
    assert (
        client_a.patch(
            f"/api/v1/organizations/{org_b_id}",
            json={"name": "Hacked B"},
            headers=_csrf(client_a),
        ).status_code
        == 403
    )
    assert (
        client_a.post(
            "/api/v1/organizations/switch",
            json={"organization_id": org_b_id},
            headers=_csrf(client_a),
        ).status_code
        == 403
    )

    # 3. Header + Path mismatch rejected
    assert (
        client_a.get(
            f"/api/v1/organizations/{org_a_id}",
            headers={ORG_ID_HEADER_NAME: org_b_id},
        ).status_code
        == 400
    )

    # 4. Invite owner role is forbidden
    assert (
        client_a.post(
            f"/api/v1/organizations/{org_a_id}/invitations",
            json={"email": "member_c@org.com", "role": "owner"},
            headers=_csrf(client_a),
        ).status_code
        == 403
    )

    # 5. Owner A invites Member C (member) and Admin D (admin)
    inv_c = client_a.post(
        f"/api/v1/organizations/{org_a_id}/invitations",
        json={"email": "member_c@org.com", "role": "member"},
        headers=_csrf(client_a),
    )
    assert inv_c.status_code == 201
    token_c = _last_token(test_settings)

    # Email mismatch rejected when User B tries to accept User C's invite
    assert (
        client_b.post(
            "/api/v1/invitations/accept",
            json={"token": token_c},
            headers=_csrf(client_b),
        ).status_code
        == 403
    )

    # Member C accepts invite; replay fails
    accept_c = client_c.post(
        "/api/v1/invitations/accept",
        json={"token": token_c},
        headers=_csrf(client_c),
    )
    assert accept_c.status_code == 200
    assert (
        client_c.post(
            "/api/v1/invitations/accept",
            json={"token": token_c},
            headers=_csrf(client_c),
        ).status_code
        == 400
    )

    # Invite Admin D
    inv_d = client_a.post(
        f"/api/v1/organizations/{org_a_id}/invitations",
        json={"email": "admin_d@org.com", "role": "admin"},
        headers=_csrf(client_a),
    )
    assert inv_d.status_code == 201
    token_d = _last_token(test_settings)
    assert (
        client_d.post(
            "/api/v1/invitations/accept",
            json={"token": token_d},
            headers=_csrf(client_d),
        ).status_code
        == 200
    )

    # 6. Member C cannot update Org A or invite users
    assert (
        client_c.patch(
            f"/api/v1/organizations/{org_a_id}",
            json={"name": "Unauthorized Rename"},
            headers=_csrf(client_c),
        ).status_code
        == 403
    )
    assert (
        client_c.post(
            f"/api/v1/organizations/{org_a_id}/invitations",
            json={"email": "someone@org.com", "role": "member"},
            headers=_csrf(client_c),
        ).status_code
        == 403
    )

    # 7. Admin D can update Member C to reviewer, but CANNOT remove Owner A or assign admin/owner
    members = client_d.get(f"/api/v1/organizations/{org_a_id}/members").json()["members"]
    owner_member = next(m for m in members if m["role"] == "owner")
    member_c_row = next(m for m in members if m["email"] == "member_c@org.com")
    admin_d_row = next(m for m in members if m["email"] == "admin_d@org.com")

    assert (
        client_d.delete(
            f"/api/v1/organizations/{org_a_id}/members/{owner_member['id']}",
            headers=_csrf(client_d),
        ).status_code
        == 403
    )
    assert (
        client_d.patch(
            f"/api/v1/organizations/{org_a_id}/members/{member_c_row['id']}",
            json={"role": "admin"},
            headers=_csrf(client_d),
        ).status_code
        == 403
    )
    assert (
        client_d.patch(
            f"/api/v1/organizations/{org_a_id}/members/{member_c_row['id']}",
            json={"role": "reviewer"},
            headers=_csrf(client_d),
        ).status_code
        == 200
    )

    # 8. Multi-org switching: Owner B invites Member C to Org B -> Member C belongs to Org A & B
    inv_cb = client_b.post(
        f"/api/v1/organizations/{org_b_id}/invitations",
        json={"email": "member_c@org.com", "role": "member"},
        headers=_csrf(client_b),
    )
    assert inv_cb.status_code == 201
    token_cb = _last_token(test_settings)
    assert (
        client_c.post(
            "/api/v1/invitations/accept",
            json={"token": token_cb},
            headers=_csrf(client_c),
        ).status_code
        == 200
    )
    c_orgs = client_c.get("/api/v1/organizations").json()["organizations"]
    assert len(c_orgs) == 2
    switch_res = client_c.post(
        "/api/v1/organizations/switch",
        json={"organization_id": org_b_id},
        headers=_csrf(client_c),
    )
    assert switch_res.status_code == 200
    assert switch_res.json()["organization"]["id"] == org_b_id

    # 9. Removing Member C from Org A immediately revokes Org A access
    assert (
        client_d.delete(
            f"/api/v1/organizations/{org_a_id}/members/{member_c_row['id']}",
            headers=_csrf(client_d),
        ).status_code
        == 204
    )
    assert client_c.get(f"/api/v1/organizations/{org_a_id}").status_code == 403

    # 10. Ownership transfer from Owner A to Admin D (atomic, requires password)
    assert (
        client_a.post(
            f"/api/v1/organizations/{org_a_id}/transfer-ownership",
            json={
                "target_user_id": admin_d_row["user_id"],
                "current_password": "wrong-password-12345",
            },
            headers=_csrf(client_a),
        ).status_code
        == 401
    )
    transfer = client_a.post(
        f"/api/v1/organizations/{org_a_id}/transfer-ownership",
        json={"target_user_id": admin_d_row["user_id"], "current_password": PW},
        headers=_csrf(client_a),
    )
    assert transfer.status_code == 200
    assert transfer.json()["organization"]["owner_user_id"] == admin_d_row["user_id"]
    assert transfer.json()["organization"]["current_user_role"] == "admin"

    # Verify exactly one active owner remains
    members_after = client_d.get(f"/api/v1/organizations/{org_a_id}/members").json()["members"]
    owners = [m for m in members_after if m["role"] == "owner"]
    assert len(owners) == 1
    assert owners[0]["user_id"] == admin_d_row["user_id"]
