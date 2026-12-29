"""End-to-end integration tests for SignalIntel Milestone 05 Market Intelligence Engine."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_engine, get_session_factory
from app.models.data_collection import (
    CollectionJob,
    DetectedChange,
    NormalizedProduct,
    PriceSnapshot,
    RawObservation,
)
from app.models.data_source import DataSource, SourcePolicy, SourceSubscription
from app.schemas.intelligence import (
    RecommendationBatchAI,
    RecommendationItemAI,
    SemanticInterpretationOutput,
)
from app.services import intelligence_service
from app.services.gemini_service import GeminiCallResult
from tests.integration.test_auth_integration import _register_and_verify


class FakeM05GeminiService:
    def __init__(self) -> None:
        self.calls = 0

    def generate_structured(
        self, *, operation: str, schema: type, **kwargs: object
    ) -> GeminiCallResult:
        self.calls += 1
        if schema is SemanticInterpretationOutput:
            return GeminiCallResult(
                text="{}",
                parsed=SemanticInterpretationOutput(
                    interpretation="Observed competitor pricing and catalog changes in the US market.",
                    potential_implication="Consider reviewing your serum price positioning.",
                    supporting_observation_ids=[],
                    limitations=["Based solely on monitored competitor observations."],
                ),
                input_tokens=110,
                output_tokens=70,
            )
        if schema is RecommendationBatchAI:
            return GeminiCallResult(
                text="{}",
                parsed=RecommendationBatchAI(
                    recommendations=[
                        RecommendationItemAI(
                            title="Review US Serum Price Positioning",
                            description="Competitor catalog shows active serum discounting.",
                            recommendation_category="pricing_review",
                            suggested_actions=["Audit own serum margins", "Track promo cadence"],
                            potential_risks=["Margin erosion if over-discounted"],
                            supporting_insight_ids=[],
                            limitations=["Limited to monitored competitors."],
                        )
                    ]
                ),
                input_tokens=140,
                output_tokens=95,
            )
        raise AssertionError(f"Unexpected schema: {schema}")


def _setup_workspace_with_m04_data(
    client: TestClient, email: str, org_name: str
) -> tuple[str, str, str, str]:
    pw = "Intelligence-Test-Passphrase-2026!"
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
    comp_id = client.post(
        "/api/v1/competitors",
        json={
            "custom_brand_name": f"{org_name} Rival",
            "organization_market_id": market_id,
            "competitor_type": "direct",
            "priority": "high",
        },
        headers={"X-Organization-ID": org_id, "X-CSRF-Token": csrf},
    ).json()["competitor"]["id"]

    # Seed approved M04 source, observation, product, price snapshot, and detected changes
    now = datetime.now(UTC)
    db = get_session_factory()()
    try:
        slug = uuid.uuid4().hex[:6]
        src = DataSource(
            source_name=f"{org_name} Rival Catalog",
            source_type="product_page",
            canonical_url=f"https://rival-{slug}.example/serum",
            normalized_url=f"https://rival-{slug}.example/serum",
            domain=f"rival-{slug}.example",
            collection_method="authorized_http_retrieval",
            verification_status="verified",
            lifecycle_status="approved",
            created_at=now,
            updated_at=now,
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
        cjob = CollectionJob(
            organization_id=uuid.UUID(org_id),
            competitor_id=uuid.UUID(comp_id),
            source_id=src.id,
            job_type="manual",
            status="completed",
            current_stage="completed",
            progress_percentage=100,
            pages_discovered=1,
            pages_processed=1,
            observations_created=1,
            changes_detected=2,
            created_at=now,
            updated_at=now,
        )
        db.add(cjob)
        db.flush()
        obs = RawObservation(
            organization_id=uuid.UUID(org_id),
            competitor_id=uuid.UUID(comp_id),
            source_id=src.id,
            collection_job_id=cjob.id,
            resource_url=src.canonical_url,
            resource_type="product_page",
            adapter_name="ecommerce_adapter",
            retrieved_at=now,
            http_status=200,
            content_hash=f"hash-{slug}",
            extraction_status="succeeded",
            data_quality_status="valid",
            created_at=now,
        )
        db.add(obs)
        db.flush()

        prod = NormalizedProduct(
            organization_id=uuid.UUID(org_id),
            competitor_id=uuid.UUID(comp_id),
            source_id=src.id,
            entity_type="product",
            product_name="Vitamin C Brightening Serum",
            normalized_product_name="vitamin c brightening serum",
            product_url=src.canonical_url,
            product_category="Serums",
            brand_name=f"{org_name} Rival",
            sku="VCS-01",
            current_price=Decimal("48.00"),
            original_price=Decimal("60.00"),
            currency="USD",
            is_on_sale=True,
            availability_status="in_stock",
            data_quality_status="valid",
            content_hash=f"phash-{slug}",
            first_observed_at=now - timedelta(days=2),
            last_observed_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(prod)
        db.flush()
        db.add(
            PriceSnapshot(
                organization_id=uuid.UUID(org_id),
                competitor_id=uuid.UUID(comp_id),
                product_id=prod.id,
                source_id=src.id,
                observation_id=obs.id,
                current_price=Decimal("48.00"),
                original_price=Decimal("60.00"),
                discount_percentage=Decimal("20.00"),
                currency="USD",
                availability_status="in_stock",
                is_on_sale=True,
                observed_at=now,
                created_at=now,
            )
        )
        db.add(
            DetectedChange(
                organization_id=uuid.UUID(org_id),
                competitor_id=uuid.UUID(comp_id),
                product_id=prod.id,
                source_id=src.id,
                collection_job_id=cjob.id,
                current_observation_id=obs.id,
                event_type="price_decreased",
                event_fingerprint=f"fp-price-{slug}",
                resource_url=src.canonical_url,
                previous_value_json={"price": "60.00", "currency": "USD"},
                current_value_json={
                    "price": "48.00",
                    "currency": "USD",
                    "percentage_change": -20.0,
                },
                change_summary="Price decreased from 60.00 to 48.00 USD (-20.00%).",
                verification_status="verified",
                observed_at=now,
                detected_at=now,
                created_at=now,
            )
        )
        db.add(
            DetectedChange(
                organization_id=uuid.UUID(org_id),
                competitor_id=uuid.UUID(comp_id),
                product_id=prod.id,
                source_id=src.id,
                collection_job_id=cjob.id,
                current_observation_id=obs.id,
                event_type="product_discovered",
                event_fingerprint=f"fp-prod-{slug}",
                resource_url=src.canonical_url,
                previous_value_json={},
                current_value_json={"product_name": "Vitamin C Brightening Serum"},
                change_summary="New product observed: Vitamin C Brightening Serum.",
                verification_status="verified",
                observed_at=now,
                detected_at=now,
                created_at=now,
            )
        )
        db.commit()
    finally:
        db.close()

    return org_id, market_id, comp_id, csrf


def test_m05_intelligence_pipeline_and_tenant_isolation(client: TestClient, monkeypatch) -> None:
    Base.metadata.create_all(bind=get_engine())
    monkeypatch.setattr(
        "app.services.intelligence_service.enqueue_intelligence_run", lambda s, rid, oid: True
    )
    org_a, market_a, comp_a, csrf_a = _setup_workspace_with_m04_data(
        client, "m05-owner-a@example.com", "Intel Alpha"
    )
    headers_a = {"X-Organization-ID": org_a, "X-CSRF-Token": csrf_a}

    # 1. Trigger intelligence run (202 Accepted)
    run_resp = client.post(
        "/api/v1/intelligence/runs",
        json={"run_type": "full_analysis", "market_id": market_a},
        headers=headers_a,
    )
    assert run_resp.status_code == 202
    run_id = run_resp.json()["run"]["id"]

    # 2. Execute run synchronously with FakeM05GeminiService
    fake_gemini = FakeM05GeminiService()
    db = get_session_factory()()
    try:
        completed = intelligence_service.execute_intelligence_run(
            db, run_id=uuid.UUID(run_id), settings=get_settings(), gemini=fake_gemini
        )
        assert completed.status in ("completed", "completed_with_warnings")
        assert completed.insight_count >= 5
        assert completed.recommendation_count >= 1
    finally:
        db.close()

    # 3. Verify Overview, Insights, Trends, Pricing, Launches, Sentiment, Opportunities, Ads, Suppliers, Recs
    ov = client.get("/api/v1/intelligence/overview", headers=headers_a)
    assert ov.status_code == 200
    assert ov.json()["overview"]["total_insights"] >= 5

    ins_res = client.get("/api/v1/intelligence/insights", headers=headers_a)
    assert ins_res.status_code == 200
    insights = ins_res.json()["insights"]
    assert len(insights) >= 5
    first_insight_id = insights[0]["id"]

    detail_res = client.get(f"/api/v1/intelligence/insights/{first_insight_id}", headers=headers_a)
    assert detail_res.status_code == 200
    assert detail_res.json()["insight"]["id"] == first_insight_id

    assert client.get("/api/v1/intelligence/trends", headers=headers_a).status_code == 200
    assert client.get("/api/v1/intelligence/pricing/overview", headers=headers_a).status_code == 200
    assert (
        client.get(
            f"/api/v1/intelligence/pricing/competitors/{comp_a}", headers=headers_a
        ).status_code
        == 200
    )
    assert client.get("/api/v1/intelligence/product-launches", headers=headers_a).status_code == 200
    assert client.get("/api/v1/intelligence/sentiment", headers=headers_a).status_code == 200
    assert client.get("/api/v1/intelligence/complaints", headers=headers_a).status_code == 200
    assert client.get("/api/v1/intelligence/advertising", headers=headers_a).status_code == 200
    assert client.get("/api/v1/intelligence/suppliers", headers=headers_a).status_code == 200

    # 4. Verify Opportunity & Recommendation workflow PATCH
    opps = client.get("/api/v1/intelligence/opportunities", headers=headers_a).json()[
        "opportunities"
    ]
    assert len(opps) >= 1
    opp_patch = client.patch(
        f"/api/v1/intelligence/opportunities/{opps[0]['id']}",
        json={"status": "saved"},
        headers=headers_a,
    )
    assert opp_patch.status_code == 200
    assert opp_patch.json()["opportunity"]["status"] == "saved"

    recs = client.get("/api/v1/intelligence/recommendations", headers=headers_a).json()[
        "recommendations"
    ]
    assert len(recs) >= 1
    rec_patch = client.patch(
        f"/api/v1/intelligence/recommendations/{recs[0]['id']}",
        json={"status": "accepted"},
        headers=headers_a,
    )
    assert rec_patch.status_code == 200
    assert rec_patch.json()["recommendation"]["status"] == "accepted"

    # 5. Cross-tenant isolation check (Org B cannot see Org A's run or insights)
    client.cookies.clear()
    org_b, _, _, csrf_b = _setup_workspace_with_m04_data(
        client, "m05-owner-b@example.com", "Intel Beta"
    )
    headers_b = {"X-Organization-ID": org_b, "X-CSRF-Token": csrf_b}
    assert client.get(f"/api/v1/intelligence/runs/{run_id}", headers=headers_b).status_code == 404
    assert (
        client.get(
            f"/api/v1/intelligence/insights/{first_insight_id}", headers=headers_b
        ).status_code
        == 404
    )
