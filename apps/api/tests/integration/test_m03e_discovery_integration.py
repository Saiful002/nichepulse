"""Integration tests for M03E AI Competitor Discovery limits, pipeline, cache, and isolation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_engine, get_session_factory
from app.models.brand import Brand
from app.models.business_profile import BusinessProfile, OrganizationMarket
from app.models.competitor import Competitor
from app.models.competitor_discovery import BusinessWebsiteAnalysis
from app.schemas.competitor_discovery import (
    BatchRelevanceEvaluationOutput,
    BusinessUnderstandingOutput,
    CandidateRelevanceEvaluation,
    CompetitorResearchOutput,
    RelevanceDimensionScore,
    ResearchedCandidateItem,
    SearchPlanOutput,
)
from app.services import competitor_discovery_service
from app.services.gemini_service import GeminiCallResult, GroundingCitation
from app.services.website_retrieval_service import ExtractedPage, WebsiteExtractionBundle
from tests.integration.test_auth_integration import _register_and_verify


class FakeGeminiService:
    """Deterministic mocked Gemini service for automated integration tests (zero paid API calls)."""

    def __init__(self, *, candidates: list[ResearchedCandidateItem] | None = None) -> None:
        self.calls: list[str] = []
        self._candidates = candidates

    def generate_structured(
        self, *, operation: str, schema: type, **kwargs: object
    ) -> GeminiCallResult:
        self.calls.append(operation)
        if schema is BusinessUnderstandingOutput:
            return GeminiCallResult(
                text="{}",
                parsed=BusinessUnderstandingOutput(
                    business_name="DewDrop Beauty",
                    website_url="https://dewdrop.example",
                    industry="Beauty & Personal Care",
                    sub_industry="Skincare",
                    niches=["Vitamin C Serums"],
                    business_model="dtc_ecommerce",
                    product_categories=["Vitamin C Serum", "Hydrating Moisturizer"],
                    target_markets=["US"],
                    brand_positioning="Clean mid-market US skincare.",
                    evidence_ids=["web_ev_1"],
                ),
                input_tokens=120,
                output_tokens=80,
            )
        if schema is SearchPlanOutput:
            return GeminiCallResult(
                text="{}",
                parsed=SearchPlanOutput(
                    queries=["US DTC vitamin C serum skincare brands"],
                    rationale="Direct US skincare competitors",
                ),
                input_tokens=50,
                output_tokens=30,
            )
        if schema is BatchRelevanceEvaluationOutput:
            return GeminiCallResult(
                text="{}",
                parsed=BatchRelevanceEvaluationOutput(
                    evaluations=[
                        CandidateRelevanceEvaluation(
                            brand_name="Lumiere Skin",
                            product_similarity=RelevanceDimensionScore(
                                points=27, explanation="Serums"
                            ),
                            market_overlap=RelevanceDimensionScore(points=24, explanation="US DTC"),
                            audience_similarity=RelevanceDimensionScore(
                                points=13, explanation="Same"
                            ),
                            price_similarity=RelevanceDimensionScore(
                                points=9, explanation="$35-$50"
                            ),
                            business_model_similarity=RelevanceDimensionScore(
                                points=9, explanation="DTC"
                            ),
                            niche_similarity=RelevanceDimensionScore(
                                points=9, explanation="Skincare"
                            ),
                            summary_reason="Direct US DTC vitamin C serum competitor.",
                        ),
                        CandidateRelevanceEvaluation(
                            brand_name="Aurora Botanicals",
                            product_similarity=RelevanceDimensionScore(
                                points=24, explanation="Serums"
                            ),
                            market_overlap=RelevanceDimensionScore(points=22, explanation="US"),
                            audience_similarity=RelevanceDimensionScore(
                                points=12, explanation="Clean"
                            ),
                            price_similarity=RelevanceDimensionScore(points=8, explanation="Mid"),
                            business_model_similarity=RelevanceDimensionScore(
                                points=8, explanation="DTC"
                            ),
                            niche_similarity=RelevanceDimensionScore(
                                points=8, explanation="Skincare"
                            ),
                            summary_reason="Strong US clean skincare competitor.",
                        ),
                        CandidateRelevanceEvaluation(
                            brand_name="WeakFit Soap",
                            product_similarity=RelevanceDimensionScore(
                                points=10, explanation="Soap"
                            ),
                            market_overlap=RelevanceDimensionScore(points=15, explanation="US"),
                            audience_similarity=RelevanceDimensionScore(
                                points=8, explanation="Broad"
                            ),
                            price_similarity=RelevanceDimensionScore(
                                points=5, explanation="Budget"
                            ),
                            business_model_similarity=RelevanceDimensionScore(
                                points=5, explanation="Retail"
                            ),
                            niche_similarity=RelevanceDimensionScore(points=5, explanation="Body"),
                            summary_reason="Weak overlap with facial serums.",
                        ),
                    ]
                ),
                input_tokens=200,
                output_tokens=150,
            )
        raise AssertionError(f"Unexpected schema {schema}")

    def generate_grounded_and_extract(
        self, *, operation: str, extraction_schema: type, **kwargs: object
    ) -> GeminiCallResult:
        self.calls.append(operation)
        cands = self._candidates or [
            # 1. Valid direct competitor (matches approved global brand)
            ResearchedCandidateItem(
                brand_name="Lumiere Skin",
                official_website_url="https://lumiereskin.example",
                business_description="US DTC vitamin C serum brand.",
                target_markets=["US"],
                business_model="dtc_ecommerce",
                product_categories=["Vitamin C Serum"],
                competitor_type="direct",
                supporting_source_urls=["https://lumiereskin.example/about"],
                short_reason="Direct US vitamin C serum rival.",
            ),
            # 2. Valid private competitor (no global brand yet)
            ResearchedCandidateItem(
                brand_name="Aurora Botanicals",
                official_website_url="https://aurorabotanicals.example",
                business_description="Clean US skincare.",
                target_markets=["US"],
                business_model="dtc_ecommerce",
                product_categories=["Hydrating Serum"],
                competitor_type="direct",
                supporting_source_urls=["https://aurorabotanicals.example/shop"],
                short_reason="Strong US skincare competitor.",
            ),
            # 3. Low relevance candidate (score 48 -> below 75 threshold)
            ResearchedCandidateItem(
                brand_name="WeakFit Soap",
                official_website_url="https://weakfitsoap.example",
                business_description="Bar soap.",
                target_markets=["US"],
                competitor_type="indirect",
                supporting_source_urls=["https://weakfitsoap.example/"],
                short_reason="Weak overlap.",
            ),
            # 4. Own brand (must be rejected)
            ResearchedCandidateItem(
                brand_name="DewDrop Beauty",
                official_website_url="https://dewdrop.example",
                target_markets=["US"],
                competitor_type="direct",
                supporting_source_urls=["https://dewdrop.example/"],
            ),
            # 5. Shared marketplace domain (must be rejected)
            ResearchedCandidateItem(
                brand_name="Amazon Skincare",
                official_website_url="https://amazon.com/skincare",
                target_markets=["US"],
                competitor_type="indirect",
                supporting_source_urls=["https://amazon.com/skincare"],
            ),
            # 6. Wrong target market (DE only -> must be rejected for US)
            ResearchedCandidateItem(
                brand_name="Berlin Derm",
                official_website_url="https://berlinderm.example",
                target_markets=["DE"],
                competitor_type="direct",
                supporting_source_urls=["https://berlinderm.example/"],
            ),
            # 7. Unverified grounding URL (no matching citation -> insufficient_evidence)
            ResearchedCandidateItem(
                brand_name="Ghost Brand",
                official_website_url="https://ghostbrand.example",
                target_markets=["US"],
                competitor_type="direct",
                supporting_source_urls=["https://hallucinated.example/fake"],
            ),
        ]
        citations = [
            GroundingCitation(
                url="https://lumiereskin.example/about",
                title="Lumiere Skin Official",
                reference="chunk_0",
            ),
            GroundingCitation(
                url="https://aurorabotanicals.example/shop",
                title="Aurora Botanicals Shop",
                reference="chunk_1",
            ),
            GroundingCitation(
                url="https://weakfitsoap.example/",
                title="WeakFit Soap",
                reference="chunk_2",
            ),
            GroundingCitation(
                url="https://berlinderm.example/",
                title="Berlin Derm",
                reference="chunk_3",
            ),
        ]
        return GeminiCallResult(
            text="{}",
            parsed=CompetitorResearchOutput(candidates=cands, limitations=[]),
            search_grounding_used=True,
            search_queries=["US DTC vitamin C serum skincare brands"],
            citations=citations,
        )


def _setup_workspace(client: TestClient, email: str, org_name: str) -> tuple[str, str, str]:
    pw = "Discovery-Test-Passphrase-2026!"
    _register_and_verify(client, get_settings(), email=email, full_name=org_name, password=pw)
    login = client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert login.status_code == 200
    csrf = client.cookies.get("np_csrf_token") or ""
    org_res = client.post(
        "/api/v1/organizations",
        json={"name": org_name, "country_code": "US", "timezone": "UTC", "default_currency": "USD"},
        headers={"X-CSRF-Token": csrf},
    )
    assert org_res.status_code == 201
    org_id = org_res.json()["organization"]["id"]

    # Create primary US market
    mkt_res = client.post(
        "/api/v1/markets",
        json={
            "country_code": "US",
            "language_code": "en-US",
            "currency_code": "USD",
            "timezone": "America/New_York",
            "is_primary": True,
        },
        headers={"X-CSRF-Token": csrf, "X-Organization-ID": org_id},
    )
    assert mkt_res.status_code == 201
    market_id = mkt_res.json()["market"]["id"]

    # Create business profile with website
    bp_res = client.put(
        "/api/v1/business-profile",
        json={
            "business_name": "DewDrop Beauty",
            "business_description": "Clean US DTC skincare.",
            "website_url": "https://dewdrop.example",
            "business_model": "dtc_ecommerce",
            "company_size_range": "1-10",
            "primary_market_country_code": "US",
            "target_customer_description": "US consumers seeking vitamin C serums",
            "primary_business_goal": "monitor_competitors",
            "business_objectives": ["monitor_competitors"],
        },
        headers={"X-CSRF-Token": csrf, "X-Organization-ID": org_id},
    )
    assert bp_res.status_code == 200
    return org_id, market_id, csrf


def test_discovery_end_to_end_limits_evidence_and_isolation(
    client: TestClient, monkeypatch
) -> None:
    Base.metadata.create_all(bind=get_engine())
    db_session = get_session_factory()()
    # Configure test settings for discovery without real Gemini or DNS calls
    settings = get_settings()
    monkeypatch.setattr(settings, "gemini_api_key", "test-mocked-key")
    monkeypatch.setattr(settings, "competitor_discovery_enabled", True)
    monkeypatch.setattr(settings, "gemini_search_grounding_enabled", True)
    monkeypatch.setattr(settings, "competitor_discovery_cooldown_minutes", 0)
    monkeypatch.setattr(
        "app.services.business_analysis_service.validate_url_for_ssrf",
        lambda url: (url, url, "dewdrop.example"),
    )
    monkeypatch.setattr(
        "app.services.business_analysis_service.retrieve_business_website",
        lambda url, s: WebsiteExtractionBundle(
            website_url=url,
            normalized_domain="dewdrop.example",
            pages=[
                ExtractedPage(
                    url=url,
                    title="DewDrop Beauty",
                    meta_description="Clean US Vitamin C Serums",
                    headings=["Vitamin C Serum"],
                    text_excerpt="US DTC skincare brand.",
                )
            ],
            content_hash="abc123hash",
        ),
    )
    monkeypatch.setattr(
        "app.services.competitor_discovery_service.enqueue_discovery_job",
        lambda s, jid, oid: True,
    )

    # Seed one approved global brand to verify brand directory reuse
    approved_brand = Brand(
        name="Lumiere Skin",
        normalized_name="lumiere skin",
        slug="lumiere-skin",
        official_website_url="https://lumiereskin.example",
        primary_domain="lumiereskin.example",
        headquarters_country_code="US",
        status="approved",
        verification_status="verified",
    )
    db_session.add(approved_brand)
    db_session.commit()

    org_id, market_id, csrf = _setup_workspace(
        client, "owner-m03e@example.com", "DewDrop Workspace"
    )

    # 1. Check availability with 0 competitors -> 5 auto slots, 10 total slots
    av1 = client.get(
        "/api/v1/competitors/discovery/availability",
        headers={"X-Organization-ID": org_id},
    )
    assert av1.status_code == 200
    assert av1.json()["available_total_slots"] == 10
    assert av1.json()["available_auto_slots"] == 5
    assert av1.json()["can_start_discovery"] is True

    # 2. Start discovery job (HTTP 202) + verify idempotency key reuse
    idem = "idem-run-001"
    start1 = client.post(
        "/api/v1/competitors/discovery/jobs",
        json={
            "organization_market_id": market_id,
            "requested_competitor_count": 5,
            "idempotency_key": idem,
        },
        headers={"X-CSRF-Token": csrf, "X-Organization-ID": org_id},
    )
    assert start1.status_code == 202
    job_id = start1.json()["job_id"]

    start_idem = client.post(
        "/api/v1/competitors/discovery/jobs",
        json={
            "organization_market_id": market_id,
            "requested_competitor_count": 5,
            "idempotency_key": idem,
        },
        headers={"X-CSRF-Token": csrf, "X-Organization-ID": org_id},
    )
    assert start_idem.status_code == 202
    assert start_idem.json()["job_id"] == job_id

    # Second concurrent job without same idempotency key must be 409 Conflict
    start_dup = client.post(
        "/api/v1/competitors/discovery/jobs",
        json={"organization_market_id": market_id, "requested_competitor_count": 3},
        headers={"X-CSRF-Token": csrf, "X-Organization-ID": org_id},
    )
    assert start_dup.status_code == 409

    # 3. Execute pipeline synchronously using FakeGeminiService (simulating worker)
    fake_gemini = FakeGeminiService()
    competitor_discovery_service.execute_discovery_job(
        db_session, job_id=uuid.UUID(job_id), settings=settings, gemini=fake_gemini
    )

    # 4. Verify job status & results
    st = client.get(
        f"/api/v1/competitors/discovery/jobs/{job_id}",
        headers={"X-Organization-ID": org_id},
    )
    assert st.status_code == 200
    assert st.json()["status"] == "completed_with_partial_results"
    assert st.json()["added_competitor_count"] == 2
    assert st.json()["skipped_candidate_count"] == 5

    res = client.get(
        f"/api/v1/competitors/discovery/jobs/{job_id}/results",
        headers={"X-Organization-ID": org_id},
    )
    assert res.status_code == 200
    added_names = [c["brand_name"] for c in res.json()["added_competitors"]]
    assert added_names == ["Lumiere Skin", "Aurora Botanicals"]
    assert res.json()["added_competitors"][0]["existing_brand_id"] == str(approved_brand.id)
    assert res.json()["added_competitors"][1]["existing_brand_id"] is None

    # 5. Verify competitors list, addition_method immutability & discovery-details endpoint
    comp_list = client.get(
        "/api/v1/competitors?addition_method=ai_discovery",
        headers={"X-Organization-ID": org_id},
    )
    assert comp_list.status_code == 200
    comps = comp_list.json()["competitors"]
    assert len(comps) == 2
    assert comp_list.json()["limits"]["active_auto_competitors"] == 2
    assert comp_list.json()["limits"]["available_auto_slots"] == 3

    first_comp_id = comps[0]["id"]
    det = client.get(
        f"/api/v1/competitors/{first_comp_id}/discovery-details",
        headers={"X-Organization-ID": org_id},
    )
    assert det.status_code == 200
    assert det.json()["discovery_details"]["addition_method"] == "ai_discovery"
    assert det.json()["discovery_details"]["relevance_score"] >= 75
    assert len(det.json()["discovery_details"]["supporting_evidence"]) >= 1

    # Attempt to mutate addition_method via PATCH must fail (extra="forbid")
    bad_patch = client.patch(
        f"/api/v1/competitors/{first_comp_id}",
        json={"addition_method": "manual"},
        headers={"X-CSRF-Token": csrf, "X-Organization-ID": org_id},
    )
    assert bad_patch.status_code == 422

    # 6. Verify 7 manual + 2 AI = 9 total -> only 1 auto slot left (min(5-2, 10-9) == 1)
    for i in range(7):
        r = client.post(
            "/api/v1/competitors",
            json={
                "custom_brand_name": f"Manual Rival {i}",
                "organization_market_id": market_id,
                "competitor_type": "direct",
                "priority": "medium",
            },
            headers={"X-CSRF-Token": csrf, "X-Organization-ID": org_id},
        )
        assert r.status_code == 201

    av2 = client.get(
        "/api/v1/competitors/discovery/availability",
        headers={"X-Organization-ID": org_id},
    )
    assert av2.json()["active_total_competitors"] == 9
    assert av2.json()["active_manual_competitors"] == 7
    assert av2.json()["active_auto_competitors"] == 2
    assert av2.json()["available_total_slots"] == 1
    assert av2.json()["available_auto_slots"] == 1

    # Archiving an AI competitor frees 1 auto slot (and 1 total slot)
    arch = client.post(
        f"/api/v1/competitors/{first_comp_id}/archive",
        headers={"X-CSRF-Token": csrf, "X-Organization-ID": org_id},
    )
    assert arch.status_code == 200
    av3 = client.get(
        "/api/v1/competitors/discovery/availability",
        headers={"X-Organization-ID": org_id},
    )
    assert av3.json()["active_auto_competitors"] == 1
    assert av3.json()["available_auto_slots"] == 2

    # 7. Verify business analysis cache was persisted
    cached_count = len(
        db_session.execute(
            select(BusinessWebsiteAnalysis).where(
                BusinessWebsiteAnalysis.organization_id == uuid.UUID(org_id)
            )
        )
        .scalars()
        .all()
    )
    assert cached_count == 1

    # 8. Cross-tenant isolation: second workspace cannot read first workspace's discovery job
    client.cookies.clear()
    org2_id, _, csrf2 = _setup_workspace(client, "other-m03e@example.com", "Other Workspace")
    cross = client.get(
        f"/api/v1/competitors/discovery/jobs/{job_id}",
        headers={"X-Organization-ID": org2_id},
    )
    assert cross.status_code == 404
    cross_res = client.get(
        f"/api/v1/competitors/discovery/jobs/{job_id}/results",
        headers={"X-Organization-ID": org2_id},
    )
    assert cross_res.status_code == 404
    db_session.close()
