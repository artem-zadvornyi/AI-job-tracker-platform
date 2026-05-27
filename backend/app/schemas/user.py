"""
User profile schema.

Mirrors `frontend/types/user.ts`. Will be hydrated from the JWT once
auth is wired up; for now `mock_service.get_user_profile()` returns the
same shape that `data/mock/user.ts` does in the frontend.
"""

from __future__ import annotations

from typing import Literal

from app.schemas.base import CamelModel

UserPlan = Literal["free", "pro", "team"]


class UserProfile(CamelModel):
    id: str
    name: str
    email: str
    initials: str
    location: str
    title: str
    experience_years: int
    resume_file_name: str
    preferred_role: str
    plan: UserPlan
