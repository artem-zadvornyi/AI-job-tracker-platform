"""Auto-save strong job matches from alerts into Applications."""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.models.alert import JobAlert
from app.schemas.application import ApplicationResponse
from app.schemas.job import JobSaveRequest, JobSearchResult
from app.services.alert_match_filter import job_fit_score
from app.services.job_exclusion_service import is_job_excluded, load_exclusion_context
from app.services.job_save_service import save_job_as_application

logger = logging.getLogger(__name__)

VALID_AUTO_SAVE_THRESHOLDS = frozenset({80, 85, 90})


def _job_score(job: JobSearchResult, relevance_by_url: dict[str, int] | None) -> int:
    if job.match_score is not None:
        return job.match_score
    return job_fit_score(job, relevance_by_url)


def maybe_auto_save_from_alert(
    db: Session,
    *,
    user_id: int,
    alert: JobAlert,
    job: JobSearchResult,
    relevance_by_url: dict[str, int] | None = None,
) -> ApplicationResponse | None:
    if not getattr(alert, "auto_save_enabled", False):
        return None

    exclusion = load_exclusion_context(db, user_id)
    if is_job_excluded(job, exclusion, show_saved=False):
        return None

    threshold = getattr(alert, "auto_save_min_score", None)
    if threshold not in VALID_AUTO_SAVE_THRESHOLDS:
        return None

    score = _job_score(job, relevance_by_url)
    if score < threshold:
        return None

    body = JobSaveRequest(
        title=job.title,
        company=job.company,
        location=job.location,
        salary=job.salary,
        source=job.source,
        url=job.url,
        description=job.description,
        match_score=job.match_score if job.match_score is not None else score,
        matched_skills=job.matched_skills or [],
        missing_skills=job.missing_skills or [],
        recommendation=job.recommendation,
    )

    try:
        return save_job_as_application(
            db,
            user_id,
            body,
            auto_saved=True,
            search_mode=alert.search_mode,
            skip_duplicate=True,
        )
    except Exception:
        logger.exception(
            "Auto-save failed for user_id=%s alert_id=%s url=%s",
            user_id,
            alert.id,
            job.url,
        )
        return None
