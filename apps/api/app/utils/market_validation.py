"""Validated ISO country, currency, BCP-47 language, and IANA timezone helpers."""

import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.exceptions import BadRequestException

# Curated ISO 3166-1 alpha-2 country codes for validation
VALID_COUNTRY_CODES: frozenset[str] = frozenset(
    {
        "US",
        "CA",
        "GB",
        "AU",
        "NZ",
        "DE",
        "FR",
        "IT",
        "ES",
        "NL",
        "BE",
        "SE",
        "NO",
        "DK",
        "FI",
        "IE",
        "CH",
        "AT",
        "PL",
        "PT",
        "JP",
        "KR",
        "SG",
        "HK",
        "IN",
        "BD",
        "AE",
        "SA",
        "BR",
        "MX",
        "ZA",
        "MY",
        "PH",
        "TH",
        "ID",
        "VN",
        "IL",
        "TR",
        "GR",
        "CZ",
        "RO",
        "HU",
    }
)

# Curated ISO 4217 currency codes
VALID_CURRENCY_CODES: frozenset[str] = frozenset(
    {
        "USD",
        "CAD",
        "GBP",
        "EUR",
        "AUD",
        "NZD",
        "CHF",
        "SEK",
        "NOK",
        "DKK",
        "PLN",
        "JPY",
        "KRW",
        "SGD",
        "HKD",
        "INR",
        "BDT",
        "AED",
        "SAR",
        "BRL",
        "MXN",
        "ZAR",
        "MYR",
        "PHP",
        "THB",
        "IDR",
        "VND",
        "ILS",
        "TRY",
        "CZK",
        "RON",
        "HUF",
    }
)

_LANGUAGE_TAG_RE = re.compile(r"^[a-z]{2,3}(?:-[A-Z]{2})?$")


def validate_country_code(value: str) -> str:
    code = value.strip().upper()
    if code not in VALID_COUNTRY_CODES:
        raise BadRequestException(f"Unsupported or invalid ISO country code: {value}")
    return code


def validate_currency_code(value: str) -> str:
    code = value.strip().upper()
    if code not in VALID_CURRENCY_CODES:
        raise BadRequestException(f"Unsupported or invalid ISO currency code: {value}")
    return code


def validate_language_code(value: str) -> str:
    cleaned = value.strip()
    parts = cleaned.split("-")
    if len(parts) == 1:
        normalized = parts[0].lower()
    elif len(parts) == 2:
        normalized = f"{parts[0].lower()}-{parts[1].upper()}"
    else:
        raise BadRequestException(f"Invalid language tag format: {value}")
    if not _LANGUAGE_TAG_RE.fullmatch(normalized):
        raise BadRequestException(f"Invalid language tag format: {value}")
    return normalized


def validate_timezone_name(value: str) -> str:
    cleaned = value.strip()
    try:
        ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        raise BadRequestException(f"Invalid IANA timezone: {value}") from exc
    return cleaned
