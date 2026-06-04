"""Job search and save-to-applications routes."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.dependencies.auth import get_current_user
from app.dependencies.db import get_db
from app.models.user import User
from app.schemas.application import ApplicationResponse
from app.schemas.job import JobSaveRequest, JobSearchResponse
from app.services import job_exclusion_service, job_match_service, job_save_service, job_search_service

router = APIRouter(tags=["jobs"])

RegionParam = Literal["everywhere", "europe", "usa", "worldwide", "slovakia"]
WorkModeParam = Literal["remote", "hybrid", "onsite", "any"]
SeniorityParam = Literal["junior", "mid", "senior", "any"]
SearchModeParam = Literal[
    "everywhere_slovakia_priority",
    "slovakia_only",
    "bratislava_hybrid",
    "europe_remote",
    "worldwide_remote",
    "europe_priority",
    "slovakia_priority",
    "germany_priority",
    "usa_priority",
    "strict_slovakia",
    "strict_germany",
    "strict_usa",
]
SourcePresetParam = Literal["all", "remote", "europe", "startup", "slovakia", "profesia", "jobicy"]
SalaryPeriodParam = Literal["year", "month", "hour", "unknown", "any"]
SalaryCurrencyParam = Literal["EUR", "USD", "GBP", "any"]
TargetCountryParam = Literal[
    "slovakia",
    "czechia",
    "germany",
    "austria",
    "europe",
    "usa",
    "worldwide",
]


@router.get(
    "/jobs/search",
    response_model=JobSearchResponse,
    response_model_by_alias=True,
    response_model_exclude_none=True,
    summary="Search jobs across multiple sources",
)
def search_jobs(
    keyword: str | None = Query(default=None, max_length=200),
    keywords: str | None = Query(
        default=None,
        max_length=2000,
        description="Pipe or comma-separated keywords for multi-role search",
    ),
    region: RegionParam = Query(default="everywhere"),
    work_mode: WorkModeParam = Query(default="any", alias="workMode"),
    seniority: SeniorityParam = Query(default="any"),
    search_mode: SearchModeParam = Query(
        default="everywhere_slovakia_priority",
        alias="searchMode",
    ),
    source_preset: SourcePresetParam = Query(default="all", alias="sourcePreset"),
    sources: str | None = Query(
        default=None,
        description="Comma-separated provider keys or preset: remotive, remoteok, arbeitnow, jobicy, profesia",
    ),
    min_salary: float | None = Query(default=None, alias="minSalary", ge=0),
    salary_currency: SalaryCurrencyParam = Query(default="any", alias="salaryCurrency"),
    salary_period: SalaryPeriodParam = Query(default="any", alias="salaryPeriod"),
    include_unknown_salary: bool = Query(default=True, alias="includeUnknownSalary"),
    target_country: TargetCountryParam | None = Query(
        default=None,
        alias="targetCountry",
    ),
    show_saved_jobs: bool = Query(default=False, alias="showSavedJobs"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobSearchResponse:
    response = job_search_service.search_jobs(
        keyword=keyword,
        keywords=keywords,
        region=region,
        work_mode=work_mode,
        seniority=seniority,
        sources=sources,
        search_mode=search_mode,
        source_preset=source_preset,
        min_salary=min_salary,
        salary_currency=salary_currency,
        salary_period=salary_period,
        include_unknown_salary=include_unknown_salary,
        target_country=target_country,
    )
    enriched = job_match_service.attach_resume_matches(
        db,
        user.id,
        response.results,
        response.relevance_by_url,
    )
    context = job_exclusion_service.load_exclusion_context(db, user.id)
    filtered = job_exclusion_service.filter_job_results(
        enriched,
        context,
        show_saved=show_saved_jobs,
    )
    return response.model_copy(
        update={"results": filtered, "total": len(filtered)}
    )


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
