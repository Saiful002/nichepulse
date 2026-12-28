"""Idempotent intelligence category seed data (M03.09)."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.monitoring import IntelligenceCategory

INTELLIGENCE_CATEGORIES: list[tuple[str, str, str, str, int]] = [
    (
        "product_launches",
        "Product Launches",
        "New SKUs, reformulations, and limited drops.",
        "collected",
        1,
    ),
    (
        "product_pricing",
        "Product Pricing",
        "List prices, unit pricing, and subscription tiers.",
        "collected",
        2,
    ),
    (
        "discounts_promotions",
        "Discounts & Promotions",
        "Sales, bundles, and promotional offers.",
        "collected",
        3,
    ),
    (
        "customer_reviews",
        "Customer Reviews",
        "Permitted public product ratings and feedback.",
        "collected",
        4,
    ),
    (
        "customer_pain_points",
        "Customer Pain Points",
        "AI-derived recurring complaints and unmet needs.",
        "derived",
        5,
    ),
    (
        "market_trends",
        "Market Trends",
        "AI-derived ingredient and category demand shifts.",
        "derived",
        6,
    ),
    (
        "product_demand",
        "Product Demand",
        "Demand signals across approved public sources.",
        "derived",
        7,
    ),
    (
        "advertising_intelligence",
        "Advertising Intelligence",
        "Public ad transparency library signals.",
        "collected",
        8,
    ),
    (
        "social_content",
        "Social Content",
        "Approved public brand announcements and campaigns.",
        "collected",
        9,
    ),
    (
        "supplier_intelligence",
        "Supplier Intelligence",
        "Permitted public supplier and packaging signals.",
        "collected",
        10,
    ),
    (
        "business_opportunities",
        "Business Opportunities",
        "AI-derived strategic gaps and product hypotheses.",
        "derived",
        11,
    ),
]


def seed_intelligence_categories(db: Session) -> int:
    """Idempotently seed all 11 reference intelligence categories."""
    now = datetime.now(UTC)
    for code, name, description, kind, sort_order in INTELLIGENCE_CATEGORIES:
        existing = db.execute(
            select(IntelligenceCategory).where(IntelligenceCategory.code == code)
        ).scalar_one_or_none()
        if existing is None:
            db.add(
                IntelligenceCategory(
                    code=code,
                    name=name,
                    description=description,
                    category_kind=kind,
                    status="active",
                    sort_order=sort_order,
                    created_at=now,
                    updated_at=now,
                )
            )
    db.commit()
    return len(INTELLIGENCE_CATEGORIES)
