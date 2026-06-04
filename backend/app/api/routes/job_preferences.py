"""Dismiss jobs and manage hidden companies."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.dependencies.auth import get_current_user
from app.dependencies.db import get_db
from app.models.user import User
from app.schemas.job_preferences import (
    DismissJobRequest,
    DismissJobResponse,
    HiddenCompaniesResponse,
    HideCompanyRequest,
    HideCompanyResponse,
    UnhideCompanyResponse,
)
from app.services import job_preferences_service

router = APIRouter(tags=["jobs"])


@router.post(
    "/jobs/dismiss",
    response_model=DismissJobResponse,
    response_model_by_alias=True,
    summary="Dismiss a job listing",
)
def dismiss_job(
    body: DismissJobRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DismissJobResponse:
    return job_preferences_service.dismiss_job(db, user.id, body)


@router.post(
    "/jobs/hide-company",
    response_model=HideCompanyResponse,
    response_model_by_alias=True,
    summary="Hide all jobs from a company",
)
def hide_company(
    body: HideCompanyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HideCompanyResponse:
    return job_preferences_service.hide_company(db, user.id, body)


@router.get(
    "/jobs/hidden-companies",
    response_model=HiddenCompaniesResponse,
    response_model_by_alias=True,
    summary="List hidden companies",
)
def list_hidden_companies(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HiddenCompaniesResponse:
    return job_preferences_service.list_hidden_companies(db, user.id)


@router.delete(
    "/jobs/hidden-companies",
    response_model=UnhideCompanyResponse,
    response_model_by_alias=True,
    summary="Remove a company from the hidden list",
)
def unhide_company(
    company: str = Query(..., min_length=1, max_length=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UnhideCompanyResponse:
    removed = job_preferences_service.unhide_company(db, user.id, company)
    return UnhideCompanyResponse(removed=removed)
