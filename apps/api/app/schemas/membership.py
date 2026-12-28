"""Team membership Pydantic schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.core.constants import OrganizationRole


class MemberResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str
    role: str
    status: str
    joined_at: datetime


class MemberListResponse(BaseModel):
    success: bool = True
    members: list[MemberResponse]


class MemberRoleUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: OrganizationRole


class MemberSingleResponse(BaseModel):
    success: bool = True
    member: MemberResponse
