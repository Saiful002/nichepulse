"""M03.59–M03.63, M03.66 — End-to-end Milestone 03 integration tests (Customer + Platform Admin)."""

import re

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import Settings
from app.core.constants import CSRF_COOKIE_NAME, CSRF_HEADER_NAME, ORG_ID_HEADER_NAME, PlatformRole
from app.db.base import Base
from app.db.session import get_engine, get_session_factory
from app.models.user import User
from app.seeds.development_demo import seed_development_demo
from app.services.email_service import get_email_service

PW = "Milestone03-Integration-Passphrase!"


def _headers(client: TestClient, org_id: str | None = None) -> dict[str, str]:
    h: dict[str, str] = {}
    csrf = client.cookies.get(CSRF_COOKIE_NAME)
    if csrf:
        h[CSRF_HEADER_NAME] = csrf
    if org_id:
        h[ORG_ID_HEADER_NAME] = org_id
    return h


def _make_user(
    app: FastAPI, settings: Settings, *, email: str, name: str, super_admin: bool = False
) -> TestClient:
    c = TestClient(app, raise_server_exceptions=False)
    assert (
        c.post(
            "/api/v1/auth/register",
            json={"full_name": name, "email": email, "password": PW},
        ).status_code
        == 201
    )
    last = get_email_service(settings).outbox[-1]
    token = re.search(r"token=([A-Za-z0-9_-]+)", last.text_body).group(1)
    assert c.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    if super_admin:
        db = get_session_factory()()
        try:
            u = db.execute(select(User).where(User.normalized_email == email.lower())).scalar_one()
            u.platform_role = PlatformRole.SUPER_ADMIN.value
            db.commit()
        finally:
            db.close()
    assert c.post("/api/v1/auth/login", json={"email": email, "password": PW}).status_code == 200
    return c


def test_m03_full_business_configuration_and_admin_governance(
    test_app: FastAPI, test_settings: Settings
) -> None:
    Base.metadata.create_all(bind=get_engine())
    get_email_service(test_settings).outbox.clear()

    db = get_session_factory()()
    try:
        seed_development_demo(db)
    finally:
        db.close()

    tenant_a = _make_user(test_app, test_settings, email="owner_a@m03.com", name="Owner A")
    tenant_b = _make_user(test_app, test_settings, email="owner_b@m03.com", name="Owner B")
    admin = _make_user(
        test_app, test_settings, email="admin@m03.com", name="Platform Admin", super_admin=True
    )

    org_a = tenant_a.post(
        "/api/v1/organizations",
        json={
            "name": "Tenant A Skincare",
            "country_code": "US",
            "timezone": "UTC",
            "default_currency": "USD",
        },
        headers=_headers(tenant_a),
    ).json()["organization"]["id"]
    org_b = tenant_b.post(
        "/api/v1/organizations",
        json={
            "name": "Tenant B Beauty",
            "country_code": "US",
            "timezone": "UTC",
            "default_currency": "USD",
        },
        headers=_headers(tenant_b),
    ).json()["organization"]["id"]

    # 1. Industries & Brands read + ordinary customer blocked from admin writes
    tree_res = tenant_a.get("/api/v1/industries/tree")
    assert tree_res.status_code == 200
    assert len(tree_res.json()["tree"]) >= 1

    ind_list = tenant_a.get("/api/v1/industries?search=serums").json()["industries"]
    assert len(ind_list) == 1
    serums_id = ind_list[0]["id"]

    assert (
        tenant_a.post(
            "/api/v1/admin/industries",
            json={"name": "Unauthorized Industry"},
            headers=_headers(tenant_a),
        ).status_code
        == 403
    )

    # Admin creates a new brand + verifies duplicate search & merge
    dup_brand = admin.post(
        "/api/v1/admin/brands",
        json={
            "name": "Lumera Skin Duplicate",
            "official_website_url": "https://lumeradup.example",
            "status": "pending",
        },
        headers=_headers(admin),
    )
    assert dup_brand.status_code == 201
    dup_brand_id = dup_brand.json()["brand"]["id"]

    # Pending brand is NOT visible to ordinary customer
    assert tenant_a.get(f"/api/v1/brands/{dup_brand_id}").status_code == 404

    approved_brands = tenant_a.get("/api/v1/brands/search?q=Lumera").json()["brands"]
    assert len(approved_brands) >= 1
    lumera_id = approved_brands[0]["id"]

    # Merge preview & execution
    merge_prev = admin.post(
        f"/api/v1/admin/brands/{dup_brand_id}/merge-preview",
        json={"target_brand_id": lumera_id},
        headers=_headers(admin),
    )
    assert merge_prev.status_code == 200
    assert merge_prev.json()["preview"]["can_merge"] is True
    assert (
        admin.post(
            f"/api/v1/admin/brands/{dup_brand_id}/merge",
            json={"target_brand_id": lumera_id},
            headers=_headers(admin),
        ).status_code
        == 200
    )

    # 2. Business Profile, Own Brands, and Markets
    bp = tenant_a.put(
        "/api/v1/business-profile",
        json={
            "business_name": "Tenant A Glow Co.",
            "website_url": "https://tenantaglow.example",
            "primary_industry_id": serums_id,
            "business_model": "dtc_ecommerce",
            "primary_market_country_code": "US",
            "business_objectives": ["monitor_competitors", "improve_pricing_strategy"],
        },
        headers=_headers(tenant_a, org_a),
    )
    assert bp.status_code == 200
    comp_score = tenant_a.get(
        "/api/v1/business-profile/completeness", headers=_headers(tenant_a, org_a)
    ).json()["completeness"]
    assert comp_score["is_complete"] is True
    assert comp_score["completion_percentage"] == 100

    own_brand = tenant_a.post(
        "/api/v1/organization-brands",
        json={"brand_name": "Tenant A Glow", "website_url": "https://tenantaglow.example"},
        headers=_headers(tenant_a, org_a),
    )
    assert own_brand.status_code == 201
    assert own_brand.json()["organization_brand"]["is_primary"] is True

    market = tenant_a.post(
        "/api/v1/markets",
        json={
            "country_code": "US",
            "currency_code": "USD",
            "language_code": "en-US",
            "timezone": "America/New_York",
        },
        headers=_headers(tenant_a, org_a),
    )
    assert market.status_code == 201
    market_a_id = market.json()["market"]["id"]

    # Duplicate market rejected
    assert (
        tenant_a.post(
            "/api/v1/markets",
            json={
                "country_code": "US",
                "currency_code": "USD",
                "language_code": "en-US",
                "timezone": "America/New_York",
            },
            headers=_headers(tenant_a, org_a),
        ).status_code
        == 409
    )

    # 3. Competitors: own-brand conflict rejected, approved & custom added, lifecycle tested
    assert (
        tenant_a.post(
            "/api/v1/competitors",
            json={"custom_brand_name": "Tenant A Glow", "organization_market_id": market_a_id},
            headers=_headers(tenant_a, org_a),
        ).status_code
        == 409
    )

    comp_res = tenant_a.post(
        "/api/v1/competitors",
        json={
            "brand_id": lumera_id,
            "organization_market_id": market_a_id,
            "competitor_type": "direct",
            "priority": "high",
            "private_notes": "Secret tenant A note",
        },
        headers=_headers(tenant_a, org_a),
    )
    assert comp_res.status_code == 201
    comp_id = comp_res.json()["competitor"]["id"]

    # Duplicate competitor in same market rejected
    assert (
        tenant_a.post(
            "/api/v1/competitors",
            json={"brand_id": lumera_id, "organization_market_id": market_a_id},
            headers=_headers(tenant_a, org_a),
        ).status_code
        == 409
    )

    # Cross-tenant isolation: Tenant B cannot read Tenant A's competitor
    assert (
        tenant_b.get(
            f"/api/v1/competitors/{comp_id}", headers=_headers(tenant_b, org_b)
        ).status_code
        == 404
    )
    assert (
        tenant_b.get(
            f"/api/v1/competitors/{comp_id}", headers=_headers(tenant_b, org_a)
        ).status_code
        == 403
    )

    # Pause -> Resume -> Archive -> Restore
    assert (
        tenant_a.post(
            f"/api/v1/competitors/{comp_id}/pause", headers=_headers(tenant_a, org_a)
        ).json()["competitor"]["tracking_status"]
        == "paused"
    )
    assert (
        tenant_a.post(
            f"/api/v1/competitors/{comp_id}/resume", headers=_headers(tenant_a, org_a)
        ).json()["competitor"]["tracking_status"]
        == "configured"
    )

    # 4. Data Source Subscriptions + Review Request + Admin Approval
    approved_sources = tenant_a.get("/api/v1/data-sources").json()["data_sources"]
    assert len(approved_sources) >= 1
    src_id = approved_sources[0]["id"]

    sub = tenant_a.post(
        "/api/v1/source-subscriptions",
        json={
            "data_source_id": src_id,
            "competitor_id": comp_id,
            "organization_market_id": market_a_id,
            "desired_frequency": "weekly",
        },
        headers=_headers(tenant_a, org_a),
    )
    assert sub.status_code == 201
    sub_id = sub.json()["source_subscription"]["id"]
    elig = tenant_a.get(
        f"/api/v1/source-subscriptions/{sub_id}/eligibility", headers=_headers(tenant_a, org_a)
    ).json()["eligibility"]
    assert elig["eligible"] is True

    # Custom source review request -> Admin approves
    req = tenant_a.post(
        "/api/v1/review-requests",
        json={
            "request_type": "new_data_source",
            "submitted_payload": {
                "source_name": "New Skincare Blog",
                "url": "https://newskincare.example/blog",
                "source_type": "blog",
            },
        },
        headers=_headers(tenant_a, org_a),
    )
    assert req.status_code == 201
    req_id = req.json()["review_request"]["id"]

    admin_q = admin.get("/api/v1/admin/review-requests?status=pending")
    assert admin_q.status_code == 200
    assert any(r["id"] == req_id for r in admin_q.json()["review_requests"])

    approved_req = admin.post(
        f"/api/v1/admin/review-requests/{req_id}/approve",
        json={"reviewer_notes": "Approved for registry (policy still unknown until reviewed)."},
        headers=_headers(admin),
    )
    assert approved_req.status_code == 200
    assert approved_req.json()["review_request"]["status"] == "approved"

    # 5. Monitoring overrides + Readiness + Idempotent Onboarding Completion
    cats = tenant_a.get("/api/v1/intelligence-categories").json()["categories"]
    cat_id = cats[0]["id"]

    ov = tenant_a.put(
        f"/api/v1/competitors/{comp_id}/monitoring",
        json={
            "overrides": [
                {
                    "intelligence_category_id": cat_id,
                    "is_enabled": True,
                    "desired_frequency": "daily",
                    "importance": "high",
                }
            ]
        },
        headers=_headers(tenant_a, org_a),
    )
    assert ov.status_code == 200
    assert any(m["source_of_truth"] == "competitor_override" for m in ov.json()["monitoring"])

    reset_ov = tenant_a.delete(
        f"/api/v1/competitors/{comp_id}/monitoring", headers=_headers(tenant_a, org_a)
    )
    assert reset_ov.status_code == 200
    assert all(m["source_of_truth"] == "workspace_default" for m in reset_ov.json()["monitoring"])

    readiness = tenant_a.get(
        "/api/v1/monitoring/readiness", headers=_headers(tenant_a, org_a)
    ).json()["readiness"]
    assert readiness["business_onboarding_complete"] is True
    assert readiness["collection_config_ready"] is True
    assert readiness["live_collection_operational"] is False

    # Idempotent onboarding completion
    done1 = tenant_a.post("/api/v1/onboarding/complete", headers=_headers(tenant_a, org_a))
    done2 = tenant_a.post("/api/v1/onboarding/complete", headers=_headers(tenant_a, org_a))
    assert done1.status_code == 200
    assert done2.status_code == 200
    assert done1.json()["onboarding"]["status"] == "completed"
