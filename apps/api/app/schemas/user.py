"""User profile Pydantic schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    avatar_url: str | None = None
    platform_role: str
    is_active: bool
    is_email_verified: bool
    email_verified_at: datetime | None = None
    last_login_at: datetime | None = None
    created_at: datetime


class UserMembershipSummary(BaseModel):
    organization_id: uuid.UUID
    organization_name: str
    organization_slug: str
    role: str
    permissions: list[str]
    status: str
    joined_at: datetime


class UserUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    avatar_url: str | None = Field(default=None, max_length=512)


class UserProfileResponse(BaseModel):
    success: bool = True
    user: UserResponse
    memberships: list[UserMembershipSummary] = Field(default_factory=list)
