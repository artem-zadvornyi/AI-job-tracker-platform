"""Schemas for dismiss / hide-company preferences."""

from __future__ import annotations

from pydantic import Field

from app.schemas.base import CamelModel


class DismissJobRequest(CamelModel):
    url: str = Field(min_length=1, max_length=2000)
    title: str | None = Field(default=None, max_length=200)
    company: str | None = Field(default=None, max_length=200)


class DismissJobResponse(CamelModel):
    dismissed: bool = True
    already_dismissed: bool = False


class HideCompanyRequest(CamelModel):
    company: str = Field(min_length=1, max_length=200)


class HideCompanyResponse(CamelModel):
    hidden: bool = True
    already_hidden: bool = False


class HiddenCompanyItem(CamelModel):
    id: int
    company: str
    created_at: str


class HiddenCompaniesResponse(CamelModel):
    companies: list[HiddenCompanyItem] = Field(default_factory=list)


class UnhideCompanyResponse(CamelModel):
    removed: bool = False
