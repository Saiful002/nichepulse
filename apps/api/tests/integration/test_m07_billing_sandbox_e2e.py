"""Full 20-step M07.163 Sandbox End-to-End Billing, Entitlements, Quotas & Isolation Test."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_engine, get_session_factory
from app.services import revenue_analytics_service
from app.services.payment_providers import MockPaymentProvider
from tests.integration.test_auth_integration import _register_and_verify


def _setup_org(client: TestClient, email: str, org_name: str) -> tuple[str, str, str]:
    pw = "Billing-Sandbox-Passphrase-2027!"
    _register_and_verify(client, get_settings(), email=email, full_name=org_name, password=pw)
    assert (
        client.post("/api/v1/auth/login", json={"email": email, "password": pw}).status_code == 200
    )
    csrf = client.cookies.get("np_csrf_token") or ""
    org_id = client.post(
        "/api/v1/organizations",
        json={"name": org_name, "country_code": "US", "timezone": "UTC", "default_currency": "USD"},
        headers={"X-CSRF-Token": csrf},
    ).json()["organization"]["id"]
    market_id = client.post(
        "/api/v1/markets",
        json={
            "country_code": "US",
            "language_code": "en-US",
            "currency_code": "USD",
            "timezone": "America/New_York",
            "is_primary": True,
        },
        headers={"X-Organization-ID": org_id, "X-CSRF-Token": csrf},
    ).json()["market"]["id"]
    return org_id, market_id, csrf


def _post_signed_mock_webhook(client: TestClient, payload: dict) -> dict:
    prov = MockPaymentProvider(get_settings())
    raw = json.dumps(payload).encode("utf-8")
    sig = prov.sign_mock_payload(raw)
    res = client.post(
        "/api/v1/billing/webhooks/mock",
        content=raw,
        headers={"X-Mock-Signature": sig, "Content-Type": "application/json"},
    )
    assert res.status_code == 200, res.text
    return res.json()["webhook"]


def test_m07_full_sandbox_billing_lifecycle_and_isolation(
    client: TestClient, monkeypatch, tmp_path: Path
) -> None:
    Base.metadata.create_all(bind=get_engine())
    settings = get_settings()
    monkeypatch.setattr(settings, "billing_provider", "mock")
    monkeypatch.setattr(settings, "billing_mode", "test")
    monkeypatch.setattr(settings, "report_storage_root", str(tmp_path))
    monkeypatch.setattr(
        "app.services.reporting_service.enqueue_report_job", lambda s, jid, oid: True
    )

    # 1. Public pricing catalog exposes all 4 plans ($19, $49, $99, $299)
    plans_res = client.get("/api/v1/billing/plans")
    assert plans_res.status_code == 200
    codes = [p["code"] for p in plans_res.json()["plans"]]
    assert codes == ["basic", "professional", "custom", "enterprise"]

    org_a, market_a, csrf_a = _setup_org(client, "m07-owner-a@example.com", "Billing Alpha")
    headers_a = {"X-Organization-ID": org_a, "X-CSRF-Token": csrf_a}

    # 2. Start Basic sandbox checkout (authoritative backend price = 1900 cents)
    chk_res = client.post(
        "/api/v1/billing/checkout",
        json={"plan_code": "basic", "billing_interval": "monthly"},
        headers=headers_a,
    )
    assert chk_res.status_code == 201
    chk = chk_res.json()["checkout"]
    assert chk["amount_minor"] == 1900

    # 3. Reject unsigned/invalid webhook
    bad_wh = client.post(
        "/api/v1/billing/webhooks/mock",
        content=b'{"id":"evt_bad","type":"checkout.session.completed","data":{}}',
        headers={"X-Mock-Signature": "invalid", "Content-Type": "application/json"},
    )
    assert bad_wh.status_code == 400

    # 4. Process signed activation webhook + verify duplicate idempotency
    evt_id = f"evt_act_{uuid.uuid4().hex[:8]}"
    act_payload = {
        "id": evt_id,
        "type": "checkout.session.completed",
        "environment": "test",
        "data": {
            "organization_id": org_a,
            "provider_session_id": chk["provider_session_id"],
            "provider_subscription_id": "sub_mock_alpha_1",
            "plan_code": "basic",
            "amount_minor": 1900,
        },
    }
    assert _post_signed_mock_webhook(client, act_payload)["status"] == "processed"
    assert _post_signed_mock_webhook(client, act_payload)["status"] == "duplicate_ignored"

    # 5. Confirm Basic entitlements (max 3 competitors, advertising_intelligence=False)
    ent = client.get("/api/v1/billing/entitlements", headers=headers_a).json()["entitlements"]
    assert ent["plan_code"] == "basic"
    assert ent["limits"]["competitors_per_workspace"] == 3
    assert ent["features"]["advertising_intelligence"] is False

    # 6. Add 3 allowed competitors, then 4th is blocked by Basic plan limit!
    for i in range(3):
        c_res = client.post(
            "/api/v1/competitors",
            json={
                "custom_brand_name": f"Basic Rival {i + 1}",
                "organization_market_id": market_a,
                "competitor_type": "direct",
                "priority": "medium",
            },
            headers=headers_a,
        )
        assert c_res.status_code == 201
    c_over = client.post(
        "/api/v1/competitors",
        json={
            "custom_brand_name": "Basic Rival 4",
            "organization_market_id": market_a,
            "competitor_type": "direct",
            "priority": "medium",
        },
        headers=headers_a,
    )
    assert c_over.status_code in (400, 409, 429)

    # 7. Generate a report and verify usage counter incremented
    rep_res = client.post(
        "/api/v1/reports",
        json={"report_type": "weekly_market", "market_id": market_a},
        headers=headers_a,
    )
    assert rep_res.status_code == 202
    usage = client.get("/api/v1/billing/usage", headers=headers_a).json()["usage"]
    assert usage["periodic_quotas"]["reports_generated"]["used"] == 1
    assert usage["resources"]["competitors"]["used"] == 3

    # 8. Preview & confirm upgrade to Professional ($49, 5 competitors)
    prev = client.post(
        "/api/v1/billing/subscription/change-preview",
        json={"target_plan_code": "professional", "billing_interval": "monthly"},
        headers=headers_a,
    ).json()["preview"]
    assert prev["change_type"] == "upgrade"
    assert prev["target_amount_minor"] == 4900

    upg = client.post(
        "/api/v1/billing/subscription/change-plan",
        json={"target_plan_code": "professional", "billing_interval": "monthly", "confirm": True},
        headers=headers_a,
    )
    assert upg.status_code == 200
    ent2 = client.get("/api/v1/billing/entitlements", headers=headers_a).json()["entitlements"]
    assert ent2["plan_code"] == "professional"
    assert ent2["limits"]["competitors_per_workspace"] == 5

    # 9. Simulate renewal invoice.paid -> invoice & payment synced
    _post_signed_mock_webhook(
        client,
        {
            "id": f"evt_inv_{uuid.uuid4().hex[:8]}",
            "type": "invoice.paid",
            "environment": "test",
            "data": {
                "organization_id": org_a,
                "provider_invoice_id": f"in_mock_{uuid.uuid4().hex[:8]}",
                "provider_payment_id": f"pi_mock_{uuid.uuid4().hex[:8]}",
                "invoice_number": "INV-2027-0001",
                "amount_minor": 4900,
                "currency": "USD",
            },
        },
    )
    assert len(client.get("/api/v1/billing/invoices", headers=headers_a).json()["invoices"]) == 1
    assert len(client.get("/api/v1/billing/payments", headers=headers_a).json()["payments"]) == 1

    # 10. Simulate payment failure -> past_due + grace period still active
    _post_signed_mock_webhook(
        client,
        {
            "id": f"evt_fail_{uuid.uuid4().hex[:8]}",
            "type": "invoice.payment_failed",
            "environment": "test",
            "data": {
                "organization_id": org_a,
                "provider_payment_id": f"pi_fail_{uuid.uuid4().hex[:8]}",
                "amount_minor": 4900,
                "failure_reason": "Insufficient funds",
            },
        },
    )
    sub_pd = client.get("/api/v1/billing/subscription", headers=headers_a).json()
    assert sub_pd["subscription"]["normalized_status"] == "past_due"
    assert sub_pd["entitlements"]["in_grace_period"] is True
    assert sub_pd["entitlements"]["is_active"] is True

    # 11. Recover payment -> active again
    _post_signed_mock_webhook(
        client,
        {
            "id": f"evt_rec_{uuid.uuid4().hex[:8]}",
            "type": "invoice.paid",
            "environment": "test",
            "data": {
                "organization_id": org_a,
                "provider_invoice_id": f"in_rec_{uuid.uuid4().hex[:8]}",
                "provider_payment_id": f"pi_rec_{uuid.uuid4().hex[:8]}",
                "amount_minor": 4900,
            },
        },
    )
    assert (
        client.get("/api/v1/billing/subscription", headers=headers_a).json()["subscription"][
            "normalized_status"
        ]
        == "active"
    )

    # 12. Cancel at period end & reactivate
    assert (
        client.post(
            "/api/v1/billing/subscription/cancel",
            json={"at_period_end": True},
            headers=headers_a,
        ).json()["subscription"]["normalized_status"]
        == "cancellation_scheduled"
    )
    assert (
        client.post("/api/v1/billing/subscription/reactivate", headers=headers_a).json()[
            "subscription"
        ]["normalized_status"]
        == "active"
    )

    # 13. Portal session & Revenue analytics verification
    portal = client.post("/api/v1/billing/portal", headers=headers_a)
    assert portal.status_code == 200
    assert "portal_url" in portal.json()["portal"]

    db = get_session_factory()()
    try:
        rev = revenue_analytics_service.calculate_revenue_analytics(db)
        assert rev["mrr_minor"] >= 4900
        assert rev["arr_minor"] == rev["mrr_minor"] * 12
        assert rev["cash_collection_minor"]["gross_collected"] >= 9800
    finally:
        db.close()

    # 14. Cross-tenant isolation check (Org B cannot see Org A's checkout or invoices)
    client.cookies.clear()
    org_b, _, csrf_b = _setup_org(client, "m07-owner-b@example.com", "Billing Beta")
    headers_b = {"X-Organization-ID": org_b, "X-CSRF-Token": csrf_b}
    assert (
        client.get(f"/api/v1/billing/checkout/{chk['checkout_id']}", headers=headers_b).status_code
        == 404
    )
    assert client.get("/api/v1/billing/invoices", headers=headers_b).json()["invoices"] == []
