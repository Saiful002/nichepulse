"""Safe, fictional development demo seed command (M03.68).

Usage:
    python -m app.seeds.development_demo
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_session_factory
from app.models.brand import Brand, BrandAlias, BrandDomain, BrandIndustry
from app.models.data_source import DataSource, SourcePolicy
from app.models.industry import Industry
from app.seeds.industries import seed_industries
from app.seeds.intelligence_categories import seed_intelligence_categories

# Fictional development-only brands on reserved RFC 2606 .example domains
DEMO_BRANDS = [
    (
        "Lumera Skin",
        "lumera-skin",
        "https://lumeraskin.example",
        "lumeraskin.example",
        "serums",
        ["Lumera"],
    ),
    (
        "PureGlow Labs",
        "pureglow-labs",
        "https://pureglowlabs.example",
        "pureglowlabs.example",
        "moisturizers",
        ["PureGlow"],
    ),
    (
        "Verdant Beauty",
        "verdant-beauty",
        "https://verdantbeauty.example",
        "verdantbeauty.example",
        "facial-cleansers",
        ["Verdant"],
    ),
    (
        "NovaDerm Studio",
        "novaderm-studio",
        "https://novadermstudio.example",
        "novadermstudio.example",
        "anti-aging-skincare",
        ["NovaDerm"],
    ),
    (
        "ClearBloom Care",
        "clearbloom-care",
        "https://clearbloomcare.example",
        "clearbloomcare.example",
        "acne-care",
        ["ClearBloom"],
    ),
]


def seed_development_demo(db: Session) -> dict[str, int]:
    """Idempotently seed reference taxonomy, categories, and fictional .example demo fixtures."""
    ind_count = seed_industries(db)
    cat_count = seed_intelligence_categories(db)
    now = datetime.now(UTC)

    brand_count = 0
    source_count = 0

    for name, slug, url, domain, industry_slug, aliases in DEMO_BRANDS:
        brand = db.execute(select(Brand).where(Brand.slug == slug)).scalar_one_or_none()
        if brand is None:
            brand = Brand(
                name=name,
                normalized_name=name.lower(),
                slug=slug,
                description=f"[DEMO FIXTURE] Fictional skincare brand {name} for development testing.",
                official_website_url=url,
                primary_domain=domain,
                headquarters_country_code="US",
                status="approved",
                verification_status="verified",
                created_at=now,
                updated_at=now,
            )
            db.add(brand)
            db.flush()

            industry = db.execute(
                select(Industry).where(Industry.slug == industry_slug)
            ).scalar_one_or_none()
            if industry is not None:
                db.add(
                    BrandIndustry(
                        brand_id=brand.id, industry_id=industry.id, is_primary=True, created_at=now
                    )
                )

            db.add(
                BrandDomain(
                    brand_id=brand.id,
                    domain=domain,
                    domain_type="official_website",
                    market_country_code="US",
                    verification_status="verified",
                    is_primary=True,
                    created_at=now,
                    updated_at=now,
                )
            )
            for alias in aliases:
                db.add(
                    BrandAlias(
                        brand_id=brand.id,
                        alias=alias,
                        normalized_alias=alias.lower(),
                        alias_type="alternative",
                        created_at=now,
                    )
                )
        brand_count += 1

        # Ensure one synthetic approved catalog source + policy per demo brand
        catalog_url = f"{url}/products"
        source = db.execute(
            select(DataSource).where(DataSource.canonical_url == catalog_url)
        ).scalar_one_or_none()
        if source is None:
            source = DataSource(
                brand_id=brand.id,
                source_name=f"{name} Official Product Catalog (Demo)",
                source_type="ecommerce_catalog",
                canonical_url=catalog_url,
                normalized_url=f"https://{domain}/products",
                domain=domain,
                market_country_code="US",
                language_code="en-US",
                currency_code="USD",
                collection_method="authorized_http",
                verification_status="verified",
                lifecycle_status="approved",
                created_at=now,
                updated_at=now,
            )
            db.add(source)
            db.flush()

            db.add(
                SourcePolicy(
                    data_source_id=source.id,
                    policy_version=1,
                    access_policy_status="allowed",
                    robots_status="reviewed",
                    terms_review_status="approved",
                    license_status="permitted_public",
                    allowed_collection_methods_json=["authorized_http", "official_api"],
                    permitted_data_categories_json=[
                        "product_launches",
                        "product_pricing",
                        "discounts_promotions",
                    ],
                    reuse_scope="global_reuse_permitted",
                    reviewed_at=now,
                    review_expires_at=now + timedelta(days=90),
                    review_notes="Synthetic demo fixture policy for development testing only.",
                    created_at=now,
                )
            )
        source_count += 1

    db.commit()
    return {
        "industries": ind_count,
        "intelligence_categories": cat_count,
        "demo_brands": brand_count,
        "demo_sources": source_count,
    }


if __name__ == "__main__":
    session = get_session_factory()()
    try:
        summary = seed_development_demo(session)
        print("Seeded development data:", summary)
    finally:
        session.close()
