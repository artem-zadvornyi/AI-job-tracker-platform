"""
Application API schemas.

Wire format matches `frontend/types/application.ts` via CamelModel aliases.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import Field

from app.schemas.base import CamelModel

ApplicationStage = Literal["saved", "applied", "interview", "offer", "rejected"]

VALID_STAGES: frozenset[str] = frozenset(
    {"saved", "applied", "interview", "offer", "rejected"}
)


class ApplicationCreate(CamelModel):
    company: str = Field(min_length=1, max_length=200)
    role: str = Field(min_length=1, max_length=200)
    location: str = Field(min_length=1, max_length=200)
    salary: Optional[str] = Field(default=None, max_length=100)
    source: Optional[str] = Field(default=None, max_length=100)
    stage: ApplicationStage = "saved"
    notes: Optional[str] = Field(default=None, max_length=5000)
    match_score: Optional[int] = Field(default=None, ge=0, le=100)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    recommendation: Optional[str] = None


class ApplicationUpdate(CamelModel):
    company: Optional[str] = Field(default=None, min_length=1, max_length=200)
    role: Optional[str] = Field(default=None, min_length=1, max_length=200)
    location: Optional[str] = Field(default=None, min_length=1, max_length=200)
    salary: Optional[str] = Field(default=None, max_length=100)
    source: Optional[str] = Field(default=None, max_length=100)
    stage: Optional[ApplicationStage] = None
    notes: Optional[str] = Field(default=None, max_length=5000)


class ApplicationResponse(CamelModel):
    id: str
    company: str
    role: str
    location: str
    salary: Optional[str] = None
    applied_at: str
    stage: ApplicationStage
    source: Optional[str] = None
    notes: Optional[str] = None
    match_score: Optional[int] = Field(default=None, ge=0, le=100)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    recommendation: Optional[str] = None
