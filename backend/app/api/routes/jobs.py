"""Job search and save-to-applications routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.dependencies.auth import get_current_user
from app.dependencies.db import get_db
from app.models.user import User
from app.schemas.application import ApplicationResponse
from app.schemas.job import JobSaveRequest, JobSearchResult
from app.services import job_match_service, job_save_service, job_search_service

router = APIRouter(tags=["jobs"])


@router.get(
    "/jobs/search",
    response_model=list[JobSearchResult],
    response_model_by_alias=True,
    response_model_exclude_none=True,
    summary="Search remote jobs",
)
def search_jobs(
    keyword: str = Query(..., min_length=1, max_length=200),
    location: str | None = Query(default=None, max_length=200),
    remote: bool = Query(default=True),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobSearchResult]:
    results = job_search_service.search_jobs(
        keyword=keyword,
        location=location,
        remote=remote,
    )
    return job_match_service.attach_resume_matches(db, user.id, results)


@router.post(
    "/jobs/save",
    response_model=ApplicationResponse,
    response_model_by_alias=True,
    response_model_exclude_none=True,
    status_code=201,
    summary="Save a job listing to the applications pipeline",
)
def save_job(
    body: JobSaveRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationResponse:
    return job_save_service.save_job_as_application(db, user.id, body)
