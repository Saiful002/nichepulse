"""End-to-end integration tests for SignalIntel Milestone 04 Data Collection & Change Engine."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import httpx
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_engine, get_session_factory
from app.models.data_source import DataSource, SourcePolicy, SourceSubscription
from app.schemas.data_collection import ChangeIntelligenceOutput
from app.services import collection_service
from app.services.gemini_service import GeminiCallResult
from tests.integration.test_auth_integration import _register_and_verify


class FakeM04GeminiService:
    def __init__(self) -> None:
        self.calls = 0

    def generate_structured(
        self, *, operation: str, schema: type, **kwargs: object
    ) -> GeminiCallResult:
        self.calls += 1
        assert schema is ChangeIntelligenceOutput
        return GeminiCallResult(
            text="{}",
            parsed=ChangeIntelligenceOutput(
                event_type="price_decreased",
                business_interpretation="Observed product price decreased by 20.00%.",
                potential_market_implication="May indicate a seasonal promotional pricing test.",
                supporting_observation_ids=[],
                limitations=["Single public product page observation."],
                requires_human_review=False,
            ),
            input_tokens=90,
            output_tokens=60,
        )


def _make_html(price: str, orig: str | None = None, avail: str = "InStock") -> str:
    extra = f'"priceBeforeDiscount": "{orig}",' if orig else ""
    return f"""
    <html><head>
      <title>Hydrating Serum</title>
      <script type="application/ld+json">
      {{
        "@context": "https://schema.org",
        "@type": "Product",
        "name": "Hydrating Serum",
        "sku": "HS-100",
        "category": "Serums",
        "offers": {{
          "@type": "Offer",
          "price": "{price}",
          {extra}
          "priceCurrency": "USD",
          "availability": "https://schema.org/{avail}"
        }}
      }}
      </script>
    </head><body><h1>Hydrating Serum</h1></body></html>
    """


def _setup_org_and_competitor(
    client: TestClient, email: str, org_name: str
) -> tuple[str, str, str, str]:
    pw = "Collection-Test-Passphrase-2026!"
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
        headers={"X-CSRF-Token": csrf, "X-Organization-ID": org_id},
    ).json()["market"]["id"]
    comp_id = client.post(
        "/api/v1/competitors",
        json={
            "custom_brand_name": "Rival Beauty",
            "custom_website_url": "https://rivalbeauty.example",
            "organization_market_id": market_id,
            "competitor_type": "direct",
            "priority": "high",
        },
        headers={"X-CSRF-Token": csrf, "X-Organization-ID": org_id},
    ).json()["competitor"]["id"]
    return org_id, market_id, comp_id, csrf


def test_m04_collection_governance_snapshots_price_changes_and_isolation(
    client: TestClient, monkeypatch
) -> None:
    Base.metadata.create_all(bind=get_engine())
    settings = get_settings()
    monkeypatch.setattr(settings, "collection_engine_enabled", True)
    monkeypatch.setattr(settings, "collection_domain_min_interval_seconds", 0.0)
    monkeypatch.setattr(
        "app.services.collection_service.enqueue_collection_job", lambda s, jid, oid: True
    )

    org_id, market_id, comp_id, csrf = _setup_org_and_competitor(
        client, "owner-m04@example.com", "SignalIntel M04 Org"
    )

    # 1. Registering an unapproved URL submits a governance ReviewRequest (NEVER auto-approved)
    unapproved = client.post(
        "/api/v1/collection/sources",
        json={
            "competitor_id": comp_id,
            "source_name": "Unreviewed Site",
            "source_url": "https://unreviewed.example/shop",
            "source_type": "product_page",
            "desired_frequency": "daily",
        },
        headers={"X-CSRF-Token": csrf, "X-Organization-ID": org_id},
    )
    assert unapproved.status_code == 201
    assert unapproved.json()["status"] == "pending_review"

    # 2. Seed an approved & policy-allowed DataSource and link it via SourceSubscription
    db = get_session_factory()()
    now = datetime.now(UTC)
    src = DataSource(
        source_name="Rival Hydrating Serum Page",
        source_type="product_page",
        canonical_url="https://rivalbeauty.example/products/hydrating-serum",
        normalized_url="https://rivalbeauty.example/products/hydrating-serum",
        domain="rivalbeauty.example",
        collection_method="authorized_http_retrieval",
        verification_status="verified",
        lifecycle_status="approved",
    )
    db.add(src)
    db.flush()
    db.add(
        SourcePolicy(
            data_source_id=src.id,
            policy_version=1,
            access_policy_status="allowed",
            robots_status="reviewed",
            terms_review_status="approved",
            license_status="public_permitted",
            allowed_collection_methods_json=["authorized_http_retrieval"],
            permitted_data_categories_json=["product_pricing"],
            reuse_scope="global_reuse_permitted",
            reviewed_at=now,
            review_expires_at=now + timedelta(days=90),
        )
    )
    db.add(
        SourceSubscription(
            organization_id=uuid.UUID(org_id),
            competitor_id=uuid.UUID(comp_id),
            data_source_id=src.id,
            organization_market_id=uuid.UUID(market_id),
            is_enabled=True,
            desired_frequency="daily",
            configuration_status="configured",
        )
    )
    db.commit()
    source_id = str(src.id)

    # 3. Trigger Run 1 ($49.99 InStock) -> product_discovered
    j1_res = client.post(
        "/api/v1/collection/jobs",
        json={"competitor_id": comp_id, "source_id": source_id, "job_type": "manual"},
        headers={"X-CSRF-Token": csrf, "X-Organization-ID": org_id},
    )
    assert j1_res.status_code == 202
    j1_id = j1_res.json()["job"]["id"]

    html_state = {"body": _make_html("49.99"), "etag": '"v1"'}

    def mock_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(
                200, text="User-agent: *\nAllow: /", headers={"content-type": "text/plain"}
            )
        if request.headers.get("If-None-Match") == html_state["etag"]:
            return httpx.Response(304, headers={"etag": html_state["etag"]})
        return httpx.Response(
            200,
            text=html_state["body"],
            headers={"content-type": "text/html", "etag": html_state["etag"]},
        )

    mock_http = httpx.Client(transport=httpx.MockTransport(mock_handler))
    fake_gemini = FakeM04GeminiService()

    collection_service.execute_collection_job(
        db,
        job_id=uuid.UUID(j1_id),
        settings=settings,
        http_client=mock_http,
        gemini=fake_gemini,
        skip_ssrf_dns=True,
    )

    # 4. Run 2 (same ETag -> 304 Not Modified) -> 0 new changes & 0 new Gemini calls
    j2_id = client.post(
        "/api/v1/collection/jobs",
        json={"competitor_id": comp_id, "source_id": source_id, "job_type": "manual"},
        headers={"X-CSRF-Token": csrf, "X-Organization-ID": org_id},
    ).json()["job"]["id"]
    calls_before_304 = fake_gemini.calls
    collection_service.execute_collection_job(
        db,
        job_id=uuid.UUID(j2_id),
        settings=settings,
        http_client=mock_http,
        gemini=fake_gemini,
        skip_ssrf_dns=True,
    )
    assert fake_gemini.calls == calls_before_304

    # 5. Run 3 (Price drops from $49.99 -> $39.99 on sale + OutOfStock)
    html_state["body"] = _make_html("39.99", orig="49.99", avail="OutOfStock")
    html_state["etag"] = '"v2"'
    j3_id = client.post(
        "/api/v1/collection/jobs",
        json={"competitor_id": comp_id, "source_id": source_id, "job_type": "manual"},
        headers={"X-CSRF-Token": csrf, "X-Organization-ID": org_id},
    ).json()["job"]["id"]
    collection_service.execute_collection_job(
        db,
        job_id=uuid.UUID(j3_id),
        settings=settings,
        http_client=mock_http,
        gemini=fake_gemini,
        skip_ssrf_dns=True,
    )

    # Verify products, price history, change feed & analytics endpoints
    prods = client.get(
        f"/api/v1/collection/competitors/{comp_id}/products",
        headers={"X-Organization-ID": org_id},
    ).json()["products"]
    assert len(prods) == 1
    prod_id = prods[0]["id"]
    assert prods[0]["current_price"] == "39.99"
    assert prods[0]["availability_status"] == "out_of_stock"

    ph = client.get(
        f"/api/v1/collection/products/{prod_id}/price-history",
        headers={"X-Organization-ID": org_id},
    ).json()
    assert ph["summary"]["latest_observed_price"] == "39.99"
    assert ph["summary"]["previous_observed_price"] == "49.99"
    assert ph["summary"]["lowest_observed_price"] == "39.99"
    assert ph["summary"]["highest_observed_price"] == "49.99"
    assert ph["summary"]["latest_change_percentage"] == "-20.00"
    assert len(ph["snapshots"]) == 2

    changes = client.get(
        "/api/v1/collection/changes",
        headers={"X-Organization-ID": org_id},
    ).json()["changes"]
    event_types = {c["event_type"] for c in changes}
    assert {
        "product_discovered",
        "price_decreased",
        "discount_started",
        "availability_changed",
    } <= event_types

    analytics = client.get(
        "/api/v1/collection/analytics/overview",
        headers={"X-Organization-ID": org_id},
    ).json()["analytics"]
    assert analytics["total_successful_collections"] == 3
    assert analytics["products_discovered"] == 1
    assert analytics["price_changes"] == 1

    # 6. Cross-tenant isolation check
    client.cookies.clear()
    org2_id, _, _, _ = _setup_org_and_competitor(client, "other-m04@example.com", "Other Org M04")
    assert (
        client.get(
            f"/api/v1/collection/jobs/{j1_id}", headers={"X-Organization-ID": org2_id}
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/collection/products/{prod_id}/price-history",
            headers={"X-Organization-ID": org2_id},
        ).status_code
        == 404
    )

    mock_http.close()
    db.close()
