"""
Job search and save schemas.
"""

from __future__ import annotations

from typing import Optional

from pydantic import Field

from app.schemas.base import CamelModel


class JobSearchResult(CamelModel):
    id: str
    title: str
    company: str
    location: str
    salary: Optional[str] = None
    source: str
    url: str
    description: str
    tags: list[str] = Field(default_factory=list)
    match_score: Optional[int] = Field(default=None, ge=0, le=100)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    recommendation: Optional[str] = None


class JobSaveRequest(CamelModel):
    title: str = Field(min_length=1, max_length=200)
    company: str = Field(min_length=1, max_length=200)
    location: str = Field(min_length=1, max_length=200)
    salary: Optional[str] = Field(default=None, max_length=100)
    source: Optional[str] = Field(default=None, max_length=100)
    url: str = Field(min_length=1, max_length=2000)
    description: Optional[str] = Field(default=None, max_length=10000)
    match_score: Optional[int] = Field(default=None, ge=0, le=100)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    recommendation: Optional[str] = None
