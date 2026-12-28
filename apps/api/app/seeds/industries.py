"""Idempotent hierarchical industry taxonomy seed data (M03.08)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.industry import Industry

INDUSTRY_TAXONOMY: list[dict[str, object]] = [
    {
        "name": "Beauty & Personal Care",
        "slug": "beauty-personal-care",
        "description": "Skincare, haircare, cosmetics, fragrance, and personal care brands.",
        "sort_order": 1,
        "children": [
            {
                "name": "Skincare",
                "slug": "skincare",
                "description": "Direct-to-consumer and retail skincare formulations.",
                "sort_order": 1,
                "children": [
                    ("Facial Cleansers", "facial-cleansers", 1),
                    ("Moisturizers", "moisturizers", 2),
                    ("Serums", "serums", 3),
                    ("Sunscreen", "sunscreen", 4),
                    ("Acne Care", "acne-care", 5),
                    ("Anti-Aging Skincare", "anti-aging-skincare", 6),
                    ("Sensitive Skin", "sensitive-skin", 7),
                    ("Body Care", "body-care", 8),
                ],
            },
            {
                "name": "Haircare",
                "slug": "haircare",
                "description": "Shampoos, treatments, and styling.",
                "sort_order": 2,
            },
            {
                "name": "Cosmetics",
                "slug": "cosmetics",
                "description": "Color cosmetics and makeup.",
                "sort_order": 3,
            },
            {
                "name": "Fragrance",
                "slug": "fragrance",
                "description": "Fine fragrance and body mists.",
                "sort_order": 4,
            },
        ],
    },
    {
        "name": "Fashion & Apparel",
        "slug": "fashion-apparel",
        "description": "Clothing, footwear, and accessories.",
        "sort_order": 2,
    },
    {
        "name": "Consumer Electronics",
        "slug": "consumer-electronics",
        "description": "Personal devices and accessories.",
        "sort_order": 3,
    },
    {
        "name": "Health & Wellness",
        "slug": "health-wellness",
        "description": "Supplements, fitness, and wellness.",
        "sort_order": 4,
    },
    {
        "name": "Food & Beverage",
        "slug": "food-beverage",
        "description": "CPG foods and functional beverages.",
        "sort_order": 5,
    },
    {
        "name": "Home & Living",
        "slug": "home-living",
        "description": "Home goods, decor, and kitchenware.",
        "sort_order": 6,
    },
    {
        "name": "Pet Products",
        "slug": "pet-products",
        "description": "Pet nutrition, grooming, and accessories.",
        "sort_order": 7,
    },
    {
        "name": "Other",
        "slug": "other",
        "description": "Other commercial verticals.",
        "sort_order": 99,
    },
]


def _upsert_industry(
    db: Session,
    *,
    name: str,
    slug: str,
    description: str,
    hierarchy_level: int,
    sort_order: int,
    parent_id: uuid.UUID | None = None,
) -> Industry:
    existing = db.execute(select(Industry).where(Industry.slug == slug)).scalar_one_or_none()
    if existing is not None:
        return existing
    now = datetime.now(UTC)
    node = Industry(
        parent_id=parent_id,
        name=name,
        slug=slug,
        description=description,
        hierarchy_level=hierarchy_level,
        status="active",
        sort_order=sort_order,
        created_at=now,
        updated_at=now,
    )
    db.add(node)
    db.flush()
    return node


def seed_industries(db: Session) -> int:
    """Idempotently seed the industry hierarchy; returns number of nodes ensured."""
    count = 0
    for top in INDUSTRY_TAXONOMY:
        top_node = _upsert_industry(
            db,
            name=str(top["name"]),
            slug=str(top["slug"]),
            description=str(top.get("description", "")),
            hierarchy_level=1,
            sort_order=int(top.get("sort_order", 0)),
        )
        count += 1
        for sub in top.get("children", []):
            sub_node = _upsert_industry(
                db,
                name=str(sub["name"]),
                slug=str(sub["slug"]),
                description=str(sub.get("description", "")),
                hierarchy_level=2,
                sort_order=int(sub.get("sort_order", 0)),
                parent_id=top_node.id,
            )
            count += 1
            for niche_name, niche_slug, niche_order in sub.get("children", []):
                _upsert_industry(
                    db,
                    name=niche_name,
                    slug=niche_slug,
                    description=f"{niche_name} specialty skincare niche.",
                    hierarchy_level=3,
                    sort_order=niche_order,
                    parent_id=sub_node.id,
                )
                count += 1
    db.commit()
    return count
