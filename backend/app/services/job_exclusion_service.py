"""Exclude saved, dismissed, and hidden-company jobs from search and alerts."""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models.application import Application
from app.models.job_preference import DismissedJob, HiddenCompany
from app.services.job_normalization import normalize_company_name, normalize_job_url
from app.schemas.job import JobSearchResult

_NOTES_URL_PATTERN = re.compile(r"URL:\s*(https?://\S+)", re.IGNORECASE)


@dataclass(frozen=True)
class JobExclusionContext:
    saved_urls: frozenset[str]
    dismissed_urls: frozenset[str]
    hidden_companies: frozenset[str]


def load_exclusion_context(db: Session, user_id: int) -> JobExclusionContext:
    saved_urls: set[str] = set()
    for row in (
        db.query(Application.job_url, Application.notes)
        .filter(Application.user_id == user_id)
        .all()
    ):
        job_url, notes = row
        if job_url and job_url.strip():
            saved_urls.add(normalize_job_url(job_url))
            continue
        if notes:
            match = _NOTES_URL_PATTERN.search(notes)
            if match:
                saved_urls.add(normalize_job_url(match.group(1)))

    dismissed_urls = {
        row.job_url_normalized
        for row in db.query(DismissedJob.job_url_normalized)
        .filter(DismissedJob.user_id == user_id)
        .all()
    }

    hidden_companies = {
        row.company_normalized
        for row in db.query(HiddenCompany.company_normalized)
        .filter(HiddenCompany.user_id == user_id)
        .all()
    }

    return JobExclusionContext(
        saved_urls=frozenset(saved_urls),
        dismissed_urls=frozenset(dismissed_urls),
        hidden_companies=frozenset(hidden_companies),
    )


def is_job_excluded(
    job: JobSearchResult,
    context: JobExclusionContext,
    *,
    show_saved: bool = False,
) -> bool:
    url_key = normalize_job_url(job.url)
    company_key = normalize_company_name(job.company)

    if not show_saved and url_key in context.saved_urls:
        return True
    if url_key in context.dismissed_urls:
        return True
    if company_key and company_key in context.hidden_companies:
        return True
    return False


def filter_job_results(
    jobs: list[JobSearchResult],
    context: JobExclusionContext,
    *,
    show_saved: bool = False,
) -> list[JobSearchResult]:
    return [
        job
        for job in jobs
        if not is_job_excluded(job, context, show_saved=show_saved)
    ]
