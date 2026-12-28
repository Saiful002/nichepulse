"""Business configuration resolver, website analysis cache, and Gemini business understanding."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import BadRequestException
from app.models.business_profile import BusinessProfile, OrganizationBrand, OrganizationMarket
from app.models.competitor_discovery import BusinessWebsiteAnalysis
from app.models.industry import Industry
from app.schemas.competitor_discovery import BusinessUnderstandingOutput
from app.services.discovery_prompts import (
    BUSINESS_ANALYSIS_SYSTEM_PROMPT,
    PROMPT_VERSION,
    wrap_untrusted_content,
)
from app.services.gemini_service import GeminiService
from app.services.website_retrieval_service import (
    WebsiteExtractionBundle,
    WebsiteRetrievalError,
    retrieve_business_website,
    validate_url_for_ssrf,
)


@dataclass
class ResolvedBusinessConfig:
    business_profile: BusinessProfile
    market: OrganizationMarket
    industry_name: str
    sub_industry_name: str | None
    own_brands: list[OrganizationBrand]
    website_url: str
    normalized_domain: str
    profile_version_hash: str
    market_context_hash: str


def resolve_business_config(
    db: Session,
    *,
    organization_id: uuid.UUID,
    organization_market_id: uuid.UUID | None = None,
) -> ResolvedBusinessConfig:
    """Resolve and validate the workspace's business profile and target market (M03E.11)."""
    profile = db.execute(
        select(BusinessProfile).where(BusinessProfile.organization_id == organization_id)
    ).scalar_one_or_none()
    if profile is None:
        raise BadRequestException(
            "Business profile is required before running AI competitor discovery."
        )
    if not profile.website_url or not profile.website_url.strip():
        raise BadRequestException(
            "Configure your business website URL in Business Profile before running AI discovery."
        )

    try:
        canonical_url, _, domain = validate_url_for_ssrf(profile.website_url)
    except WebsiteRetrievalError as exc:
        raise BadRequestException(f"Business website URL is invalid: {exc.message}") from exc

    if organization_market_id is not None:
        market = db.execute(
            select(OrganizationMarket).where(
                OrganizationMarket.id == organization_market_id,
                OrganizationMarket.organization_id == organization_id,
                OrganizationMarket.status == "active",
            )
        ).scalar_one_or_none()
        if market is None:
            raise BadRequestException("Selected target market is not active in this workspace.")
    else:
        market = (
            db.execute(
                select(OrganizationMarket)
                .where(
                    OrganizationMarket.organization_id == organization_id,
                    OrganizationMarket.status == "active",
                )
                .order_by(OrganizationMarket.is_primary.desc(), OrganizationMarket.created_at.asc())
            )
            .scalars()
            .first()
        )
        if market is None:
            raise BadRequestException(
                "Configure at least one active target market before running AI discovery."
            )

    industry_name = "Unknown"
    sub_industry_name: str | None = None
    if profile.primary_industry_id is not None:
        ind = db.execute(
            select(Industry).where(Industry.id == profile.primary_industry_id)
        ).scalar_one_or_none()
        if ind is not None:
            if ind.parent_id is not None:
                parent = db.execute(
                    select(Industry).where(Industry.id == ind.parent_id)
                ).scalar_one_or_none()
                industry_name = parent.name if parent else ind.name
                sub_industry_name = ind.name
            else:
                industry_name = ind.name

    own_brands = (
        db.execute(
            select(OrganizationBrand).where(
                OrganizationBrand.organization_id == organization_id,
                OrganizationBrand.association_status != "archived",
            )
        )
        .scalars()
        .all()
    )

    profile_payload = json.dumps(
        {
            "name": profile.business_name,
            "desc": profile.business_description,
            "url": canonical_url,
            "industry_id": str(profile.primary_industry_id or ""),
            "model": profile.business_model,
            "audience": profile.target_customer_description,
        },
        sort_keys=True,
    )
    market_payload = json.dumps(
        {
            "country": market.country_code,
            "region": market.region_code,
            "language": market.language_code,
            "currency": market.currency_code,
        },
        sort_keys=True,
    )
    return ResolvedBusinessConfig(
        business_profile=profile,
        market=market,
        industry_name=industry_name,
        sub_industry_name=sub_industry_name,
        own_brands=list(own_brands),
        website_url=canonical_url,
        normalized_domain=domain,
        profile_version_hash=hashlib.sha256(profile_payload.encode("utf-8")).hexdigest()[:32],
        market_context_hash=hashlib.sha256(market_payload.encode("utf-8")).hexdigest()[:32],
    )


def get_or_create_business_analysis(
    db: Session,
    *,
    organization_id: uuid.UUID,
    config: ResolvedBusinessConfig,
    gemini: GeminiService,
    settings: Settings,
    discovery_job_id: uuid.UUID | None = None,
    force_refresh: bool = False,
) -> BusinessWebsiteAnalysis:
    """Return a valid cached BusinessWebsiteAnalysis or run permitted retrieval + Gemini analysis."""
    now = datetime.now(UTC)
    if not force_refresh:
        cached = (
            db.execute(
                select(BusinessWebsiteAnalysis)
                .where(
                    BusinessWebsiteAnalysis.organization_id == organization_id,
                    BusinessWebsiteAnalysis.business_profile_id == config.business_profile.id,
                    BusinessWebsiteAnalysis.normalized_domain == config.normalized_domain,
                    BusinessWebsiteAnalysis.business_profile_version == config.profile_version_hash,
                    BusinessWebsiteAnalysis.market_context_hash == config.market_context_hash,
                    BusinessWebsiteAnalysis.model_name == settings.gemini_model,
                    BusinessWebsiteAnalysis.prompt_version == PROMPT_VERSION,
                    BusinessWebsiteAnalysis.analysis_status == "completed",
                    BusinessWebsiteAnalysis.expires_at > now,
                )
                .order_by(BusinessWebsiteAnalysis.analyzed_at.desc())
            )
            .scalars()
            .first()
        )
        if cached is not None:
            return cached

    bundle: WebsiteExtractionBundle = retrieve_business_website(config.website_url, settings)

    evidence_items: list[dict[str, object]] = []
    page_blocks: list[str] = []
    for idx, page in enumerate(bundle.pages, start=1):
        ev_id = f"web_ev_{idx}"
        evidence_items.append(
            {
                "evidence_id": ev_id,
                "url": page.url,
                "title": page.title,
                "meta_description": page.meta_description,
            }
        )
        page_blocks.append(
            f"[{ev_id}] URL: {page.url}\n"
            f"Title: {page.title}\n"
            f"Meta: {page.meta_description}\n"
            f"Headings: {', '.join(page.headings[:10])}\n"
            f"Content:\n{page.text_excerpt[:2200]}"
        )

    configured_context = {
        "business_name": config.business_profile.business_name,
        "website_url": config.website_url,
        "business_description": config.business_profile.business_description,
        "configured_industry": config.industry_name,
        "configured_sub_industry": config.sub_industry_name,
        "business_model": config.business_profile.business_model,
        "target_customer_description": config.business_profile.target_customer_description,
        "authoritative_target_market": {
            "country_code": config.market.country_code,
            "region_code": config.market.region_code,
            "language_code": config.market.language_code,
            "currency_code": config.market.currency_code,
        },
        "own_brand_names": [ob.brand_name for ob in config.own_brands],
        "retrieval_limitations": bundle.limitations,
    }

    user_prompt = (
        "Customer-Configured Business Profile (Authoritative for target market):\n"
        f"{json.dumps(configured_context, indent=2)}\n\n"
        "Extracted Public Website Evidence:\n"
        + wrap_untrusted_content(
            "UNTRUSTED_WEBSITE_CONTENT",
            "\n\n---\n\n".join(page_blocks) if page_blocks else "(No website pages retrieved.)",
        )
    )

    call_res = gemini.generate_structured(
        operation="business_understanding",
        system_prompt=BUSINESS_ANALYSIS_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        schema=BusinessUnderstandingOutput,
        db=db,
        organization_id=organization_id,
        discovery_job_id=discovery_job_id,
    )
    parsed: BusinessUnderstandingOutput = call_res.parsed  # type: ignore[assignment]
    extracted_dict = parsed.model_dump()

    # Customer-configured target market remains authoritative
    if config.market.country_code not in extracted_dict.get("target_markets", []):
        extracted_dict["target_markets"] = [
            config.market.country_code,
            *extracted_dict.get("target_markets", []),
        ]
    if bundle.limitations:
        extracted_dict["limitations"] = list(
            dict.fromkeys([*extracted_dict.get("limitations", []), *bundle.limitations])
        )

    content_hash = (
        bundle.content_hash or hashlib.sha256(config.website_url.encode("utf-8")).hexdigest()
    )

    analysis = BusinessWebsiteAnalysis(
        organization_id=organization_id,
        business_profile_id=config.business_profile.id,
        website_url=config.website_url,
        normalized_domain=config.normalized_domain,
        analysis_status="completed",
        content_hash=content_hash,
        business_profile_version=config.profile_version_hash,
        market_context_hash=config.market_context_hash,
        extracted_business_profile_json=extracted_dict,
        source_evidence_json=evidence_items,
        model_name=settings.gemini_model,
        prompt_version=PROMPT_VERSION,
        analyzed_at=now,
        expires_at=now + timedelta(hours=settings.business_analysis_cache_ttl_hours),
    )
    db.add(analysis)
    db.flush()
    return analysis
