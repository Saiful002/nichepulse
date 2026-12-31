"""Unit tests for SignalIntel Milestone 06 scheduling, storage security, HTML XSS & PDF validation."""

import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.services.report_data_service import resolve_reporting_period
from app.services.report_entitlement_service import PLAN_ENTITLEMENTS
from app.services.report_renderer_service import (
    render_report_html,
    render_report_pdf,
    validate_pdf_bytes,
)
from app.services.report_storage_service import (
    LocalReportStorage,
    create_signed_download_token,
    sanitize_filename,
    verify_signed_download_token,
)
from app.services.reporting_service import compute_next_run_at


def test_timezone_period_and_month_end_schedule_handling() -> None:
    ref = datetime(2026, 2, 10, 12, 0, tzinfo=UTC)
    start, end = resolve_reporting_period(
        preset="calendar_month",
        start_date=None,
        end_date=None,
        tz_name="America/New_York",
        reference_utc=ref,
    )
    assert start < end
    assert start.month == 1 and end.month in (1, 2)

    # Monthly schedule on day 31 in February clamps cleanly to Feb 28 (non-leap year 2026)
    nxt = compute_next_run_at(
        frequency="monthly",
        config={"day_of_month": 31, "delivery_hour": 9, "delivery_minute": 0},
        tz_name="UTC",
        after_utc=datetime(2026, 2, 1, 10, 0, tzinfo=UTC),
    )
    assert nxt is not None
    assert nxt.month == 2 and nxt.day == 28 and nxt.hour == 9


def test_signed_download_token_verification_and_tamper_rejection() -> None:
    settings = get_settings()
    org_id = uuid.uuid4()
    rep_id = uuid.uuid4()

    token, _ = create_signed_download_token(
        settings=settings, organization_id=org_id, report_id=rep_id, ttl_minutes=15
    )
    assert verify_signed_download_token(
        settings=settings, token=token, expected_report_id=rep_id, expected_organization_id=org_id
    ) == (org_id, rep_id)

    # Wrong report ID or tampered token rejected
    assert (
        verify_signed_download_token(
            settings=settings, token=token, expected_report_id=uuid.uuid4()
        )
        is None
    )
    assert (
        verify_signed_download_token(
            settings=settings, token=token + "tamper", expected_report_id=rep_id
        )
        is None
    )


def test_local_storage_blocks_path_traversal_and_sanitizes_filenames(tmp_path: Path) -> None:
    storage = LocalReportStorage(str(tmp_path))
    assert sanitize_filename("../../etc/passwd <script>.pdf") == "etc-passwd-script-pdf"

    with pytest.raises(ValueError):
        storage.read_bytes("../../secret.txt")
    with pytest.raises(ValueError):
        storage.save_bytes(
            organization_id=uuid.uuid4(),
            report_id=uuid.uuid4(),
            version=1,
            ext="exe",
            data=b"bad",
        )


def test_html_xss_escaping_and_pdf_generation_validation() -> None:
    settings = get_settings()
    snapshot = {
        "metadata": {
            "brand": "SignalIntel",
            "report_title": "Weekly <script>alert(1)</script> Brief",
            "report_type": "weekly_market",
            "workspace_name": "Acme & Co",
            "business_name": "Acme Skincare",
            "market": "US (USD)",
            "timezone": "UTC",
            "period_start": "2026-12-01T00:00:00+00:00",
            "period_end": "2026-12-08T00:00:00+00:00",
            "generated_at": "2026-12-08T10:00:00+00:00",
            "confidentiality": "Confidential",
        },
        "sections": [
            {"key": "executive_summary", "title": "Executive Summary", "enabled": True, "order": 1},
            {"key": "pricing_analysis", "title": "Pricing", "enabled": True, "order": 2},
            {"key": "sources_methodology", "title": "Methodology", "enabled": True, "order": 3},
        ],
        "kpis": {
            "total_insights": 2,
            "monitored_competitors": 1,
            "products_observed": 1,
            "opportunities_count": 0,
            "recommendations_count": 1,
        },
        "executive_summary": {
            "headline": "Observed <b>Market</b> Signals",
            "overview": "Deterministic overview with unicode: café & €50.",
            "key_findings": [],
            "recommended_actions": ["Review pricing"],
        },
        "insights_by_category_counts": {"pricing": 1},
        "insights": [],
        "trends": [],
        "pricing_by_currency": {
            "USD": [
                {
                    "competitor_name": "Rival Brand",
                    "product_name": "Hydrating Serum",
                    "current_price": 49.0,
                    "currency": "USD",
                    "availability_status": "in_stock",
                }
            ]
        },
        "sentiment_analyses": [],
        "opportunities": [],
        "recommendations": [],
        "evidence_references": [],
        "data_coverage": {
            "monitored_competitors": 1,
            "approved_sources": 1,
            "valid_observations": 1,
            "missing_evidence_categories": [],
            "scope_disclaimer": "Observed competitors only.",
        },
        "historical_comparison": {},
    }

    html_out = render_report_html(snapshot)
    assert "<script>alert(1)</script>" not in html_out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out

    pdf_bytes, pages = render_report_pdf(snapshot, settings)
    ok, err = validate_pdf_bytes(pdf_bytes, page_count=pages, settings=settings)
    assert ok is True, err
    assert pages >= 2
    assert pdf_bytes.startswith(b"%PDF-")

    # Corrupted PDF fails validation
    bad_ok, _ = validate_pdf_bytes(b"not a pdf", page_count=1, settings=settings)
    assert bad_ok is False


def test_subscription_entitlement_tiers_defined() -> None:
    assert PLAN_ENTITLEMENTS["basic"].monthly_price_usd == 19
    assert PLAN_ENTITLEMENTS["professional"].monthly_price_usd == 49
    assert PLAN_ENTITLEMENTS["custom_competitor_monitoring"].monthly_price_usd == 99
    assert PLAN_ENTITLEMENTS["enterprise"].monthly_price_usd == 299
