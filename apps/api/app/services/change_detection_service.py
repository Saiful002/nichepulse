"""Normalization, Decimal price math, deterministic hashing, snapshots & change detection (M04.21-34)."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.data_collection import (
    DetectedChange,
    NormalizedProduct,
    PriceSnapshot,
    ProductSnapshot,
    ProductVariant,
    RawObservation,
)
from app.schemas.data_collection import AdapterObservationOutput, ExtractedProductOrService
from app.services.brand_service import normalize_brand_name
from app.utils.market_validation import validate_currency_code


def compute_discount_percentage(
    original_price: Decimal | None, current_price: Decimal | None
) -> Decimal | None:
    """Deterministically calculate discount percentage using Decimal arithmetic."""
    if original_price is None or current_price is None:
        return None
    if original_price <= Decimal("0") or current_price < Decimal("0"):
        return None
    if current_price >= original_price:
        return Decimal("0.00")
    pct = ((original_price - current_price) / original_price) * Decimal("100")
    return pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def compute_price_change_metrics(
    *,
    previous_price: Decimal | None,
    current_price: Decimal | None,
    previous_currency: str | None,
    current_currency: str | None,
) -> dict[str, Any] | None:
    """Precise Decimal price comparison guarding against zero price & currency mismatch (M04.27)."""
    if previous_price is None or current_price is None:
        return None
    if previous_price <= Decimal("0") or current_price < Decimal("0"):
        return None
    if not previous_currency or not current_currency:
        return None
    if previous_currency.upper() != current_currency.upper():
        return None
    if current_price == previous_price:
        return None

    diff = (current_price - previous_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    pct = ((current_price - previous_price) / previous_price) * Decimal("100")
    pct_q = pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {
        "previous_price": str(previous_price.quantize(Decimal("0.01"))),
        "current_price": str(current_price.quantize(Decimal("0.01"))),
        "absolute_difference": str(diff),
        "percentage_change": str(pct_q),
        "currency": current_currency.upper(),
        "direction": "price_increased" if diff > Decimal("0") else "price_decreased",
    }


def compute_product_content_hash(item: ExtractedProductOrService) -> str:
    """Deterministic SHA-256 hash over normalized product fields (excludes volatile timestamps)."""
    payload = {
        "entity_type": item.entity_type,
        "name": " ".join(item.product_name.split()).strip().lower(),
        "category": (item.product_category or "").strip().lower(),
        "desc": " ".join(item.description.split()).strip().lower(),
        "avail": item.availability_status,
        "price": str(item.current_price) if item.current_price is not None else None,
        "orig": str(item.original_price) if item.original_price is not None else None,
        "curr": (item.currency or "").upper(),
        "sale": item.is_on_sale,
        "promo": (item.promo_text or "").strip().lower(),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def compute_event_fingerprint(
    *,
    organization_id: uuid.UUID,
    competitor_id: uuid.UUID,
    resource_url: str,
    event_type: str,
    previous_value: dict[str, Any],
    current_value: dict[str, Any],
) -> str:
    """Deterministic fingerprint to prevent duplicate change events across retries (M04.34)."""
    raw = json.dumps(
        {
            "org": str(organization_id),
            "comp": str(competitor_id),
            "url": resource_url,
            "type": event_type,
            "prev": previous_value,
            "curr": current_value,
        },
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def assess_product_data_quality(item: ExtractedProductOrService, currency_valid: bool) -> str:
    """Rule-based data quality classification (never arbitrary percentages, M04.59)."""
    if not item.product_name or not item.product_url:
        return "rejected"
    if item.current_price is not None and not currency_valid:
        return "partial"
    if item.current_price is not None and currency_valid and item.availability_status != "unknown":
        return "verified"
    if item.current_price is not None or item.entity_type == "service":
        return "valid"
    return "partial"


def _record_deduped_change(
    db: Session,
    *,
    organization_id: uuid.UUID,
    competitor_id: uuid.UUID,
    source_id: uuid.UUID,
    collection_job_id: uuid.UUID,
    product_id: uuid.UUID | None,
    event_type: str,
    resource_url: str,
    previous_value: dict[str, Any],
    current_value: dict[str, Any],
    change_summary: str,
    observed_at: datetime,
    previous_observation_id: uuid.UUID | None,
    current_observation_id: uuid.UUID | None,
    verification_status: str = "verified",
) -> DetectedChange | None:
    fp = compute_event_fingerprint(
        organization_id=organization_id,
        competitor_id=competitor_id,
        resource_url=resource_url,
        event_type=event_type,
        previous_value=previous_value,
        current_value=current_value,
    )
    existing = db.execute(
        select(DetectedChange).where(
            DetectedChange.organization_id == organization_id,
            DetectedChange.event_fingerprint == fp,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return None

    now = datetime.now(UTC)
    ev = DetectedChange(
        organization_id=organization_id,
        competitor_id=competitor_id,
        source_id=source_id,
        collection_job_id=collection_job_id,
        product_id=product_id,
        event_type=event_type,
        event_fingerprint=fp,
        resource_url=resource_url[:1024],
        previous_value_json=previous_value,
        current_value_json=current_value,
        change_summary=change_summary,
        observed_at=observed_at,
        detected_at=now,
        previous_observation_id=previous_observation_id,
        current_observation_id=current_observation_id,
        verification_status=verification_status,
        created_at=now,
    )
    try:
        with db.begin_nested():
            db.add(ev)
            db.flush()
        return ev
    except IntegrityError:
        return None


def persist_observation_and_detect_changes(
    db: Session,
    *,
    organization_id: uuid.UUID,
    competitor_id: uuid.UUID,
    source_id: uuid.UUID,
    collection_job_id: uuid.UUID,
    observation_output: AdapterObservationOutput,
    settings: Settings,
) -> tuple[RawObservation, list[DetectedChange], set[uuid.UUID]]:
    """Persist immutable RawObservation, normalize products/variants, create snapshots & changes."""
    now = observation_output.retrieved_at
    expires_at = now + timedelta(days=settings.raw_observation_retention_days)

    prev_obs = (
        db.execute(
            select(RawObservation)
            .where(
                RawObservation.organization_id == organization_id,
                RawObservation.source_id == source_id,
                RawObservation.resource_url == observation_output.resource_url,
                RawObservation.extraction_status == "succeeded",
            )
            .order_by(RawObservation.retrieved_at.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )

    raw_obs = RawObservation(
        organization_id=organization_id,
        competitor_id=competitor_id,
        source_id=source_id,
        collection_job_id=collection_job_id,
        resource_url=observation_output.resource_url[:1024],
        resource_type=observation_output.resource_type,
        adapter_name=observation_output.adapter_name,
        retrieved_at=now,
        http_status=observation_output.http_status,
        content_type=observation_output.content_type,
        etag=observation_output.etag,
        last_modified=observation_output.last_modified,
        content_hash=observation_output.content_hash,
        raw_excerpt=observation_output.clean_text_excerpt[:2500],
        raw_metadata_json=observation_output.metadata,
        extraction_status=(
            "not_modified"
            if observation_output.not_modified
            else observation_output.extraction_status
        ),
        data_quality_status="valid" if not observation_output.error_code else "unverified",
        error_code=observation_output.error_code,
        expires_at=expires_at,
        created_at=now,
    )
    db.add(raw_obs)
    db.flush()

    detected_changes: list[DetectedChange] = []
    seen_product_ids: set[uuid.UUID] = set()

    if observation_output.not_modified:
        return raw_obs, detected_changes, seen_product_ids

    # If page has no structured products, still detect meaningful page content changes
    if not observation_output.products and prev_obs is not None:
        if prev_obs.content_hash != raw_obs.content_hash:
            ev = _record_deduped_change(
                db,
                organization_id=organization_id,
                competitor_id=competitor_id,
                source_id=source_id,
                collection_job_id=collection_job_id,
                product_id=None,
                event_type="page_content_changed",
                resource_url=raw_obs.resource_url,
                previous_value={"content_hash": prev_obs.content_hash},
                current_value={
                    "content_hash": raw_obs.content_hash,
                    "page_title": observation_output.page_title,
                },
                change_summary=f"Page content changed on {observation_output.page_title or raw_obs.resource_url}.",
                observed_at=now,
                previous_observation_id=prev_obs.id,
                current_observation_id=raw_obs.id,
            )
            if ev is not None:
                detected_changes.append(ev)

    for item in observation_output.products:
        # Validate currency if provided
        clean_currency: str | None = None
        currency_valid = False
        if item.currency:
            try:
                clean_currency = validate_currency_code(item.currency)
                currency_valid = True
            except Exception:
                clean_currency = None
                currency_valid = False

        quality = assess_product_data_quality(item, currency_valid)
        if quality == "rejected":
            continue

        prod_hash = compute_product_content_hash(item)
        existing = db.execute(
            select(NormalizedProduct).where(
                NormalizedProduct.organization_id == organization_id,
                NormalizedProduct.competitor_id == competitor_id,
                NormalizedProduct.source_id == source_id,
                NormalizedProduct.product_url == item.product_url[:1024],
            )
        ).scalar_one_or_none()

        if existing is None:
            prod = NormalizedProduct(
                organization_id=organization_id,
                competitor_id=competitor_id,
                source_id=source_id,
                entity_type=item.entity_type,
                external_product_id=item.external_product_id,
                product_name=item.product_name[:240],
                normalized_product_name=normalize_brand_name(item.product_name)[:240],
                product_url=item.product_url[:1024],
                product_category=item.product_category,
                brand_name=item.brand_name,
                description=item.description,
                sku=item.sku,
                image_url=item.image_url,
                availability_status=item.availability_status,
                current_price=item.current_price,
                original_price=item.original_price,
                currency=clean_currency,
                is_on_sale=item.is_on_sale,
                promo_text=item.promo_text,
                is_removed=False,
                consecutive_missing_runs=0,
                data_quality_status=quality,
                first_observed_at=now,
                last_observed_at=now,
                content_hash=prod_hash,
                created_at=now,
                updated_at=now,
            )
            db.add(prod)
            db.flush()
            seen_product_ids.add(prod.id)

            snap = ProductSnapshot(
                organization_id=organization_id,
                product_id=prod.id,
                observation_id=raw_obs.id,
                product_name=prod.product_name,
                description=prod.description,
                product_category=prod.product_category,
                availability_status=prod.availability_status,
                promo_text=prod.promo_text,
                product_url=prod.product_url,
                content_hash=prod_hash,
                observed_at=now,
                created_at=now,
            )
            db.add(snap)
            db.flush()
            prod.current_snapshot_id = snap.id

            if item.current_price is not None and clean_currency:
                db.add(
                    PriceSnapshot(
                        organization_id=organization_id,
                        competitor_id=competitor_id,
                        product_id=prod.id,
                        source_id=source_id,
                        observation_id=raw_obs.id,
                        original_price=item.original_price,
                        current_price=item.current_price,
                        currency=clean_currency,
                        discount_percentage=compute_discount_percentage(
                            item.original_price, item.current_price
                        ),
                        is_on_sale=item.is_on_sale,
                        availability_status=item.availability_status,
                        observed_at=now,
                        created_at=now,
                    )
                )

            _sync_variants(db, organization_id=organization_id, product=prod, item=item)

            ev = _record_deduped_change(
                db,
                organization_id=organization_id,
                competitor_id=competitor_id,
                source_id=source_id,
                collection_job_id=collection_job_id,
                product_id=prod.id,
                event_type="product_discovered",
                resource_url=prod.product_url,
                previous_value={},
                current_value={
                    "product_name": prod.product_name,
                    "entity_type": prod.entity_type,
                    "current_price": (
                        str(prod.current_price) if prod.current_price is not None else None
                    ),
                    "currency": prod.currency,
                },
                change_summary=f"New {prod.entity_type} discovered: {prod.product_name}.",
                observed_at=now,
                previous_observation_id=None,
                current_observation_id=raw_obs.id,
            )
            if ev is not None:
                detected_changes.append(ev)

            if item.promo_text:
                p_ev = _record_deduped_change(
                    db,
                    organization_id=organization_id,
                    competitor_id=competitor_id,
                    source_id=source_id,
                    collection_job_id=collection_job_id,
                    product_id=prod.id,
                    event_type="promotion_detected",
                    resource_url=prod.product_url,
                    previous_value={},
                    current_value={"promo_text": item.promo_text},
                    change_summary=f"Promotion detected on {prod.product_name}: {item.promo_text}.",
                    observed_at=now,
                    previous_observation_id=None,
                    current_observation_id=raw_obs.id,
                )
                if p_ev is not None:
                    detected_changes.append(p_ev)
        else:
            seen_product_ids.add(existing.id)
            prev_obs_id = prev_obs.id if prev_obs else None
            existing.consecutive_missing_runs = 0
            existing.is_removed = False
            existing.last_observed_at = now
            existing.data_quality_status = quality

            # 1. Price change detection
            price_metrics = compute_price_change_metrics(
                previous_price=existing.current_price,
                current_price=item.current_price,
                previous_currency=existing.currency,
                current_currency=clean_currency,
            )
            if price_metrics is not None:
                direction = price_metrics["direction"]
                label = "increased" if direction == "price_increased" else "decreased"
                ev = _record_deduped_change(
                    db,
                    organization_id=organization_id,
                    competitor_id=competitor_id,
                    source_id=source_id,
                    collection_job_id=collection_job_id,
                    product_id=existing.id,
                    event_type=direction,
                    resource_url=existing.product_url,
                    previous_value={
                        "price": price_metrics["previous_price"],
                        "currency": price_metrics["currency"],
                    },
                    current_value={
                        "price": price_metrics["current_price"],
                        "currency": price_metrics["currency"],
                        "absolute_difference": price_metrics["absolute_difference"],
                        "percentage_change": price_metrics["percentage_change"],
                    },
                    change_summary=(
                        f"{existing.product_name} price {label} from "
                        f"{price_metrics['currency']} {price_metrics['previous_price']} to "
                        f"{price_metrics['currency']} {price_metrics['current_price']} "
                        f"({price_metrics['percentage_change']}%)."
                    ),
                    observed_at=now,
                    previous_observation_id=prev_obs_id,
                    current_observation_id=raw_obs.id,
                )
                if ev is not None:
                    detected_changes.append(ev)

            # 2. Discount started / ended
            if not existing.is_on_sale and item.is_on_sale:
                ev = _record_deduped_change(
                    db,
                    organization_id=organization_id,
                    competitor_id=competitor_id,
                    source_id=source_id,
                    collection_job_id=collection_job_id,
                    product_id=existing.id,
                    event_type="discount_started",
                    resource_url=existing.product_url,
                    previous_value={"is_on_sale": False},
                    current_value={
                        "is_on_sale": True,
                        "original_price": str(item.original_price) if item.original_price else None,
                        "current_price": str(item.current_price) if item.current_price else None,
                    },
                    change_summary=f"Discount started on {existing.product_name}.",
                    observed_at=now,
                    previous_observation_id=prev_obs_id,
                    current_observation_id=raw_obs.id,
                )
                if ev is not None:
                    detected_changes.append(ev)
            elif existing.is_on_sale and not item.is_on_sale:
                ev = _record_deduped_change(
                    db,
                    organization_id=organization_id,
                    competitor_id=competitor_id,
                    source_id=source_id,
                    collection_job_id=collection_job_id,
                    product_id=existing.id,
                    event_type="discount_ended",
                    resource_url=existing.product_url,
                    previous_value={"is_on_sale": True},
                    current_value={"is_on_sale": False},
                    change_summary=f"Discount ended on {existing.product_name}.",
                    observed_at=now,
                    previous_observation_id=prev_obs_id,
                    current_observation_id=raw_obs.id,
                )
                if ev is not None:
                    detected_changes.append(ev)

            # 3. Availability change
            if (
                existing.availability_status != item.availability_status
                and item.availability_status != "unknown"
            ):
                ev = _record_deduped_change(
                    db,
                    organization_id=organization_id,
                    competitor_id=competitor_id,
                    source_id=source_id,
                    collection_job_id=collection_job_id,
                    product_id=existing.id,
                    event_type="availability_changed",
                    resource_url=existing.product_url,
                    previous_value={"availability_status": existing.availability_status},
                    current_value={"availability_status": item.availability_status},
                    change_summary=(
                        f"{existing.product_name} availability changed from "
                        f"{existing.availability_status} to {item.availability_status}."
                    ),
                    observed_at=now,
                    previous_observation_id=prev_obs_id,
                    current_observation_id=raw_obs.id,
                )
                if ev is not None:
                    detected_changes.append(ev)

            # 4. Promotion change
            if (existing.promo_text or "") != (item.promo_text or "") and item.promo_text:
                ev = _record_deduped_change(
                    db,
                    organization_id=organization_id,
                    competitor_id=competitor_id,
                    source_id=source_id,
                    collection_job_id=collection_job_id,
                    product_id=existing.id,
                    event_type="promotion_changed" if existing.promo_text else "promotion_detected",
                    resource_url=existing.product_url,
                    previous_value={"promo_text": existing.promo_text},
                    current_value={"promo_text": item.promo_text},
                    change_summary=f"Promotional messaging updated on {existing.product_name}: {item.promo_text}.",
                    observed_at=now,
                    previous_observation_id=prev_obs_id,
                    current_observation_id=raw_obs.id,
                )
                if ev is not None:
                    detected_changes.append(ev)

            # 5. Product metadata change (name / description / category)
            if (
                existing.product_name != item.product_name[:240]
                or existing.description != item.description
                or existing.product_category != item.product_category
            ):
                ev = _record_deduped_change(
                    db,
                    organization_id=organization_id,
                    competitor_id=competitor_id,
                    source_id=source_id,
                    collection_job_id=collection_job_id,
                    product_id=existing.id,
                    event_type="product_updated",
                    resource_url=existing.product_url,
                    previous_value={
                        "product_name": existing.product_name,
                        "product_category": existing.product_category,
                    },
                    current_value={
                        "product_name": item.product_name[:240],
                        "product_category": item.product_category,
                    },
                    change_summary=f"Product details updated for {item.product_name[:240]}.",
                    observed_at=now,
                    previous_observation_id=prev_obs_id,
                    current_observation_id=raw_obs.id,
                )
                if ev is not None:
                    detected_changes.append(ev)

            # Record new PriceSnapshot whenever a valid price is observed (append-only history)
            if item.current_price is not None and clean_currency:
                db.add(
                    PriceSnapshot(
                        organization_id=organization_id,
                        competitor_id=competitor_id,
                        product_id=existing.id,
                        source_id=source_id,
                        observation_id=raw_obs.id,
                        original_price=item.original_price,
                        current_price=item.current_price,
                        currency=clean_currency,
                        discount_percentage=compute_discount_percentage(
                            item.original_price, item.current_price
                        ),
                        is_on_sale=item.is_on_sale,
                        availability_status=item.availability_status,
                        observed_at=now,
                        created_at=now,
                    )
                )

            # Update NormalizedProduct & create ProductSnapshot ONLY if content_hash changed
            if existing.content_hash != prod_hash:
                existing.product_name = item.product_name[:240]
                existing.normalized_product_name = normalize_brand_name(item.product_name)[:240]
                existing.product_category = item.product_category
                existing.description = item.description
                existing.image_url = item.image_url or existing.image_url
                existing.availability_status = item.availability_status
                existing.current_price = item.current_price
                existing.original_price = item.original_price
                existing.currency = clean_currency or existing.currency
                existing.is_on_sale = item.is_on_sale
                existing.promo_text = item.promo_text
                existing.content_hash = prod_hash
                existing.updated_at = now

                snap = ProductSnapshot(
                    organization_id=organization_id,
                    product_id=existing.id,
                    observation_id=raw_obs.id,
                    product_name=existing.product_name,
                    description=existing.description,
                    product_category=existing.product_category,
                    availability_status=existing.availability_status,
                    promo_text=existing.promo_text,
                    product_url=existing.product_url,
                    content_hash=prod_hash,
                    observed_at=now,
                    created_at=now,
                )
                db.add(snap)
                db.flush()
                existing.current_snapshot_id = snap.id

            _sync_variants(db, organization_id=organization_id, product=existing, item=item)

    db.flush()
    return raw_obs, detected_changes, seen_product_ids


def _sync_variants(
    db: Session,
    *,
    organization_id: uuid.UUID,
    product: NormalizedProduct,
    item: ExtractedProductOrService,
) -> None:
    if not item.variants:
        return
    now = datetime.now(UTC)
    existing_vars = (
        db.execute(
            select(ProductVariant).where(
                ProductVariant.organization_id == organization_id,
                ProductVariant.product_id == product.id,
            )
        )
        .scalars()
        .all()
    )
    by_key = {(v.external_variant_id or v.variant_name.lower()): v for v in existing_vars}

    for v in item.variants:
        key = v.external_variant_id or v.variant_name.lower()
        cur = by_key.get(key)
        if cur is None:
            db.add(
                ProductVariant(
                    organization_id=organization_id,
                    product_id=product.id,
                    external_variant_id=v.external_variant_id,
                    variant_name=v.variant_name[:200],
                    sku=v.sku,
                    current_price=v.current_price,
                    currency=v.currency,
                    availability_status=v.availability_status,
                    attributes_json=v.attributes,
                    created_at=now,
                    updated_at=now,
                )
            )
        else:
            cur.current_price = v.current_price
            cur.currency = v.currency or cur.currency
            cur.availability_status = v.availability_status
            cur.updated_at = now


def confirm_missing_products(
    db: Session,
    *,
    organization_id: uuid.UUID,
    competitor_id: uuid.UUID,
    source_id: uuid.UUID,
    collection_job_id: uuid.UUID,
    seen_product_ids: set[uuid.UUID],
    settings: Settings,
) -> list[DetectedChange]:
    """Require consecutive missing runs on successful collections before confirming removal (M04.26)."""
    if not seen_product_ids:
        return []

    tracked = (
        db.execute(
            select(NormalizedProduct).where(
                NormalizedProduct.organization_id == organization_id,
                NormalizedProduct.competitor_id == competitor_id,
                NormalizedProduct.source_id == source_id,
                NormalizedProduct.is_removed.is_(False),
            )
        )
        .scalars()
        .all()
    )
    now = datetime.now(UTC)
    removed_events: list[DetectedChange] = []

    for prod in tracked:
        if prod.id in seen_product_ids:
            continue
        prod.consecutive_missing_runs += 1
        prod.updated_at = now
        if prod.consecutive_missing_runs >= settings.collection_disappearance_threshold:
            prod.is_removed = True
            ev = _record_deduped_change(
                db,
                organization_id=organization_id,
                competitor_id=competitor_id,
                source_id=source_id,
                collection_job_id=collection_job_id,
                product_id=prod.id,
                event_type="product_removed_confirmed",
                resource_url=prod.product_url,
                previous_value={"is_removed": False, "product_name": prod.product_name},
                current_value={
                    "is_removed": True,
                    "consecutive_missing_runs": prod.consecutive_missing_runs,
                },
                change_summary=(
                    f"{prod.product_name} was not observed across "
                    f"{prod.consecutive_missing_runs} consecutive successful collections."
                ),
                observed_at=now,
                previous_observation_id=None,
                current_observation_id=None,
                verification_status="verified",
            )
            if ev is not None:
                removed_events.append(ev)

    db.flush()
    return removed_events
