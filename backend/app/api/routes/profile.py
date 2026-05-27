"""`GET /profile` — authenticated user profile."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.dependencies.auth import get_current_user
from app.models.user import User
from app.schemas.user import UserProfile
from app.services import mock_service

router = APIRouter(tags=["profile"])


@router.get(
    "/profile",
    response_model=UserProfile,
    response_model_by_alias=True,
    response_model_exclude_none=True,
    summary="Current user profile",
)
def read_profile(_user: User = Depends(get_current_user)) -> UserProfile:
    """Return the authenticated user's profile. JWT-bound later."""
    return mock_service.get_user_profile()
