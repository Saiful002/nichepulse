"""Organization workspace Pydantic schemas with timezone, country, and currency validation."""

import re
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

_ISO_COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
_ISO_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def _validate_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        raise ValueError("Invalid IANA timezone identifier.") from exc
    return value


def _validate_country(value: str) -> str:
    upper = value.strip().upper()
    if not _ISO_COUNTRY_RE.fullmatch(upper):
        raise ValueError("country_code must be a 2-letter ISO code (e.g. US).")
    return upper


def _validate_currency(value: str) -> str:
    upper = value.strip().upper()
    if not _ISO_CURRENCY_RE.fullmatch(upper):
        raise ValueError("default_currency must be a 3-letter ISO code (e.g. USD).")
    return upper


class OrganizationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=2, max_length=160)
    country_code: str = Field(default="US", min_length=2, max_length=2)
    timezone: str = Field(default="America/New_York", min_length=2, max_length=64)
    default_currency: str = Field(default="USD", min_length=3, max_length=3)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Workspace name must be at least 2 non-whitespace characters.")
        return cleaned

    @field_validator("country_code")
    @classmethod
    def check_country(cls, value: str) -> str:
        return _validate_country(value)

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str) -> str:
        return _validate_timezone(value)

    @field_validator("default_currency")
    @classmethod
    def check_currency(cls, value: str) -> str:
        return _validate_currency(value)


class OrganizationUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=160)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    timezone: str | None = Field(default=None, min_length=2, max_length=64)
    default_currency: str | None = Field(default=None, min_length=3, max_length=3)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Workspace name must be at least 2 non-whitespace characters.")
        return cleaned

    @field_validator("country_code")
    @classmethod
    def check_country(cls, value: str | None) -> str | None:
        return _validate_country(value) if value is not None else None

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str | None) -> str | None:
        return _validate_timezone(value) if value is not None else None

    @field_validator("default_currency")
    @classmethod
    def check_currency(cls, value: str | None) -> str | None:
        return _validate_currency(value) if value is not None else None


class OrganizationSwitchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_id: uuid.UUID


class TransferOwnershipRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_user_id: uuid.UUID
    current_password: str = Field(..., min_length=1, max_length=256)


class OrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    owner_user_id: uuid.UUID
    status: str
    timezone: str
    country_code: str
    default_currency: str
    created_at: datetime
    updated_at: datetime
    current_user_role: str | None = None
    permissions: list[str] = Field(default_factory=list)
    member_count: int | None = None


class OrganizationSingleResponse(BaseModel):
    success: bool = True
    organization: OrganizationResponse


class OrganizationListResponse(BaseModel):
    success: bool = True
    organizations: list[OrganizationResponse]
