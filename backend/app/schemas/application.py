"""
Application API schemas.

Wire format matches `frontend/types/application.ts` via CamelModel aliases.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import Field

from app.schemas.base import CamelModel

ApplicationStage = Literal["saved", "applied", "interview", "offer", "rejected"]

ApplicationStatus = Literal[
    "saved",
    "needs_resume_update",
    "needs_cover_letter",
    "ready_to_apply",
    "applied",
    "interview",
    "offer",
    "rejected",
]

VALID_STAGES: frozenset[str] = frozenset(
    {"saved", "applied", "interview", "offer", "rejected"}
)

VALID_APPLICATION_STATUSES: frozenset[str] = frozenset(
    {
        "saved",
        "needs_resume_update",
        "needs_cover_letter",
        "ready_to_apply",
        "applied",
        "interview",
        "offer",
        "rejected",
    }
)


class ApplicationCreate(CamelModel):
    company: str = Field(min_length=1, max_length=200)
    role: str = Field(min_length=1, max_length=200)
    location: str = Field(min_length=1, max_length=200)
    salary: Optional[str] = Field(default=None, max_length=100)
    source: Optional[str] = Field(default=None, max_length=100)
    stage: ApplicationStage = "saved"
    application_status: ApplicationStatus = "saved"
    status_reason: Optional[str] = None
    notes: Optional[str] = Field(default=None, max_length=5000)
    match_score: Optional[int] = Field(default=None, ge=0, le=100)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    recommendation: Optional[str] = None
    strengths: list[str] = Field(default_factory=list)
    match_explanation: Optional[str] = None
    priority_score: Optional[int] = Field(default=None, ge=0, le=100)
    auto_saved: bool = False
    job_url: Optional[str] = Field(default=None, max_length=2000)
    cover_letter_short: Optional[str] = None
    cover_letter_full: Optional[str] = None


class CoverLetterResponse(CamelModel):
    cover_letter_short: str
    cover_letter_full: str


class ApplicationUpdate(CamelModel):
    company: Optional[str] = Field(default=None, min_length=1, max_length=200)
    role: Optional[str] = Field(default=None, min_length=1, max_length=200)
    location: Optional[str] = Field(default=None, min_length=1, max_length=200)
    salary: Optional[str] = Field(default=None, max_length=100)
    source: Optional[str] = Field(default=None, max_length=100)
    stage: Optional[ApplicationStage] = None
    application_status: Optional[ApplicationStatus] = None
    status_reason: Optional[str] = None
    notes: Optional[str] = Field(default=None, max_length=5000)


class ApplicationResponse(CamelModel):
    id: str
    company: str
    role: str
    location: str
    salary: Optional[str] = None
    applied_at: str
    stage: ApplicationStage
    application_status: ApplicationStatus = "saved"
    status_reason: Optional[str] = None
    source: Optional[str] = None
    notes: Optional[str] = None
    match_score: Optional[int] = Field(default=None, ge=0, le=100)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    recommendation: Optional[str] = None
    strengths: list[str] = Field(default_factory=list)
    match_explanation: Optional[str] = None
    priority_score: Optional[int] = Field(default=None, ge=0, le=100)
    auto_saved: bool = False
    job_url: Optional[str] = Field(default=None, max_length=2000)
    cover_letter_short: Optional[str] = None
    cover_letter_full: Optional[str] = None


class ApplicationStatusResponse(CamelModel):
    application_status: ApplicationStatus
    status_reason: str
    message: str
