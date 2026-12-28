"""M03.57 — Unit tests for URL normalization, market validation, source eligibility & contract."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.core.exceptions import BadRequestException
from app.models.data_source import DataSource, SourcePolicy
from app.schemas.source_monitoring import (
    CollectionConfigurationContract,
    CollectionMarketContract,
    CollectionMonitoringContract,
    CollectionSourceContract,
)
from app.services.source_service import evaluate_source_eligibility
from app.utils.market_validation import (
    validate_country_code,
    validate_currency_code,
    validate_language_code,
    validate_timezone_name,
)
from app.utils.url_normalization import is_shared_marketplace_domain, normalize_website_url


def test_url_normalization_and_ssrf_prechecks() -> None:
    canonical, normalized, domain = normalize_website_url(
        "HTTPS://WWW.LumeraSkin.Example/Products/?utm_source=ig&sort=price#top"
    )
    assert canonical == "https://www.lumeraskin.example/Products?sort=price"
    assert normalized == "https://lumeraskin.example/products?sort=price"
    assert domain == "lumeraskin.example"

    for bad_url in (
        "javascript:alert(1)",
        "file:///etc/passwd",
        "https://user:pass@example.com",
        "http://localhost:8000/admin",
        "http://127.0.0.1/internal",
        "http://169.254.169.254/latest/meta-data/",
        "http://192.168.1.10/secret",
        "https://internal.local/data",
    ):
        with pytest.raises(BadRequestException):
            normalize_website_url(bad_url)

    assert is_shared_marketplace_domain("amazon.com") is True
    assert is_shared_marketplace_domain("lumeraskin.example") is False


def test_market_reference_validation() -> None:
    assert validate_country_code("us") == "US"
    assert validate_currency_code("usd") == "USD"
    assert validate_language_code("EN-us") == "en-US"
    assert validate_timezone_name("America/New_York") == "America/New_York"

    with pytest.raises(BadRequestException):
        validate_country_code("ZZ")
    with pytest.raises(BadRequestException):
        validate_currency_code("FAKE")
    with pytest.raises(BadRequestException):
        validate_language_code("not_a_valid_tag_123")
    with pytest.raises(BadRequestException):
        validate_timezone_name("Mars/Olympus_Mons")


def test_source_eligibility_fail_closed_rules() -> None:
    now = datetime.now(UTC)
    src = DataSource(
        id=uuid.uuid4(),
        source_name="Demo Catalog",
        source_type="ecommerce_catalog",
        canonical_url="https://lumeraskin.example/products",
        normalized_url="https://lumeraskin.example/products",
        domain="lumeraskin.example",
        collection_method="authorized_http",
        lifecycle_status="approved",
        verification_status="verified",
    )

    # Missing policy -> ineligible
    assert evaluate_source_eligibility(source=src, policy=None).eligible is False

    # Unknown policy -> ineligible
    unknown_pol = SourcePolicy(policy_version=1, access_policy_status="unknown")
    assert evaluate_source_eligibility(source=src, policy=unknown_pol).eligible is False

    # Expired policy -> ineligible
    expired_pol = SourcePolicy(
        policy_version=2,
        access_policy_status="allowed",
        allowed_collection_methods_json=["authorized_http"],
        permitted_data_categories_json=["product_pricing"],
        reuse_scope="global_reuse_permitted",
        review_expires_at=now - timedelta(days=1),
    )
    assert (
        evaluate_source_eligibility(source=src, policy=expired_pol).reason_code
        == "policy_review_expired"
    )

    # Valid policy -> eligible for permitted method/category, ineligible for unpermitted
    valid_pol = SourcePolicy(
        policy_version=3,
        access_policy_status="allowed",
        allowed_collection_methods_json=["authorized_http"],
        permitted_data_categories_json=["product_pricing"],
        reuse_scope="tenant_specific_only",
        review_expires_at=now + timedelta(days=30),
    )
    assert (
        evaluate_source_eligibility(
            source=src,
            policy=valid_pol,
            requested_method="authorized_http",
            requested_category="product_pricing",
            required_reuse_scope="tenant_specific_only",
        ).eligible
        is True
    )
    assert (
        evaluate_source_eligibility(
            source=src,
            policy=valid_pol,
            requested_category="customer_reviews",
        ).reason_code
        == "category_not_permitted"
    )
    assert (
        evaluate_source_eligibility(
            source=src,
            policy=valid_pol,
            required_reuse_scope="global_reuse_permitted",
        ).reason_code
        == "incompatible_reuse_scope"
    )


def test_collection_configuration_contract_validation() -> None:
    contract = CollectionConfigurationContract(
        schema_version="1.0",
        organization_id=uuid.uuid4(),
        competitor_id=uuid.uuid4(),
        brand_id=uuid.uuid4(),
        market=CollectionMarketContract(
            country_code="US",
            language_code="en-US",
            currency_code="USD",
            timezone="America/New_York",
        ),
        source=CollectionSourceContract(
            source_id=uuid.uuid4(),
            source_type="ecommerce_catalog",
            canonical_url="https://lumeraskin.example/products",
            collection_method="authorized_http",
            policy_version=1,
            eligible=True,
        ),
        monitoring=CollectionMonitoringContract(
            categories=["product_launches", "product_pricing"],
            desired_frequency="weekly",
            priority="high",
        ),
        configuration_version=2,
    )
    dumped = contract.model_dump()
    assert dumped["schema_version"] == "1.0"
    assert dumped["source"]["eligible"] is True
