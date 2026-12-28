"""Authenticated user profile endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.auth import CurrentAuthDep
from app.db.session import get_db
from app.schemas.user import UserProfileResponse, UserResponse, UserUpdateRequest
from app.services import user_service

router = APIRouter(prefix="/users", tags=["Users"])
DbDep = Annotated[Session, Depends(get_db)]


@router.get("/me", response_model=UserProfileResponse, summary="Get current user profile")
async def get_my_profile(db: DbDep, auth: CurrentAuthDep) -> UserProfileResponse:
    memberships = user_service.list_user_memberships(db, user_id=auth.user.id)
    return UserProfileResponse(
        user=UserResponse.model_validate(auth.user),
        memberships=memberships,
    )


@router.patch("/me", response_model=UserProfileResponse, summary="Update permitted profile fields")
async def update_my_profile(
    payload: UserUpdateRequest,
    db: DbDep,
    auth: CurrentAuthDep,
) -> UserProfileResponse:
    updated_user = user_service.update_user_profile(
        db,
        user=auth.user,
        full_name=payload.full_name,
        avatar_url=payload.avatar_url,
    )
    memberships = user_service.list_user_memberships(db, user_id=updated_user.id)
    return UserProfileResponse(
        user=UserResponse.model_validate(updated_user),
        memberships=memberships,
    )
