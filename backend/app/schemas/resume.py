"""
Resume and AI match schemas.
"""

from __future__ import annotations

from typing import Optional

from pydantic import Field

from app.schemas.base import CamelModel


class JobMatchResult(CamelModel):
    match_score: int = Field(ge=0, le=100)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    recommendation: str = ""


class ResumeResponse(CamelModel):
    id: str
    filename: str
    extracted_text: str
    extracted_skills: list[str]
    summary: str
    created_at: str


class ResumeUploadResponse(CamelModel):
    resume: ResumeResponse
    message: str = "Resume uploaded and parsed successfully"
