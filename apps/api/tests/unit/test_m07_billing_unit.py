"""Unit tests for SignalIntel Milestone 07 plans, ceilings, mock webhook signatures & prod guards."""

import json

import pytest

from app.core.config import Settings, get_settings
from app.services.entitlement_service import DEFAULT_PLANS_SPEC, ResolvedEntitlements
from app.services.payment_providers import MockPaymentProvider, PaddlePaymentProvider


def test_commercial_plan_pricing_in_integer_minor_units() -> None:
    by_code = {p["code"]: p for p in DEFAULT_PLANS_SPEC}
    assert by_code["basic"]["amount_minor"] == 1900
    assert by_code["professional"]["amount_minor"] == 4900
    assert by_code["custom"]["amount_minor"] == 9900
    assert by_code["enterprise"]["amount_minor"] == 29900
    for p in DEFAULT_PLANS_SPEC:
        assert isinstance(p["amount_minor"], int)
        assert p["limits"]["competitors_per_workspace"] <= 10
        assert p["limits"]["auto_competitors_per_workspace"] <= 5


def test_entitlement_platform_ceilings_cannot_be_exceeded() -> None:
    ent = ResolvedEntitlements(
        organization_id="org-1",
        plan_code="enterprise",
        plan_name="Enterprise",
        subscription_status="active",
        is_active=True,
        is_trial=False,
        in_grace_period=False,
        features={"advertising_intelligence": True},
        limits={"competitors_per_workspace": 999, "auto_competitors_per_workspace": 50},
    )
    assert ent.get_limit("competitors_per_workspace") == 10
    assert ent.get_limit("auto_competitors_per_workspace") == 5


def test_mock_provider_hmac_signature_and_tamper_rejection() -> None:
    settings = get_settings()
    prov = MockPaymentProvider(settings)
    body = json.dumps(
        {
            "id": "evt_mock_test_1",
            "type": "checkout.session.completed",
            "environment": "test",
            "data": {
                "organization_id": "11111111-1111-1111-1111-111111111111",
                "plan_code": "basic",
            },
        }
    ).encode("utf-8")
    sig = prov.sign_mock_payload(body)
    norm = prov.verify_and_normalize_webhook(raw_body=body, signature_header=sig)
    assert norm.normalized_type == "subscription_activated"
    assert norm.plan_code == "basic"

    with pytest.raises(ValueError):
        prov.verify_and_normalize_webhook(raw_body=body, signature_header="bad-signature")


def test_production_forbids_mock_payment_provider_when_billing_enabled() -> None:
    with pytest.raises(ValueError, match="Mock payment provider cannot be activated"):
        Settings(
            APP_ENV="production",
            JWT_SECRET_KEY="a-very-strong-production-secret-key-with-high-entropy-2027!",
            AUTH_COOKIE_SECURE=True,
            ALLOWED_ORIGINS="https://app.signalintel.io",
            CORS_ORIGINS="https://app.signalintel.io",
            BILLING_ENABLED=True,
            BILLING_PROVIDER="mock",
        )


def test_paddle_webhook_signature_verification_and_normalization() -> None:
    settings = Settings(
        BILLING_PROVIDER="paddle",
        BILLING_MODE="test",
        PADDLE_WEBHOOK_SECRET="pdl_ntfset_test_secret_12345",
    )
    prov = PaddlePaymentProvider(settings)
    assert prov.base_url == "https://sandbox-api.paddle.com"

    body = json.dumps(
        {
            "event_id": "evt_pdl_01",
            "event_type": "subscription.activated",
            "data": {
                "id": "sub_pdl_01",
                "customer_id": "ctm_pdl_01",
                "currency_code": "USD",
                "custom_data": {
                    "organization_id": "11111111-1111-1111-1111-111111111111",
                    "plan_code": "professional",
                },
                "current_billing_period": {
                    "starts_at": "2027-01-02T00:00:00Z",
                    "ends_at": "2027-02-02T00:00:00Z",
                },
            },
        }
    ).encode("utf-8")
    sig = prov.sign_paddle_payload(body, ts="1798869900")
    norm = prov.verify_and_normalize_webhook(raw_body=body, signature_header=sig)
    assert norm.provider == "paddle"
    assert norm.normalized_type == "subscription_activated"
    assert norm.plan_code == "professional"
    assert norm.provider_subscription_id == "sub_pdl_01"

    with pytest.raises(ValueError, match="Invalid Paddle webhook signature"):
        prov.verify_and_normalize_webhook(raw_body=body, signature_header="ts=1798869900;h1=bad")
