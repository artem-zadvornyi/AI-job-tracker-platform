"""Minimum fit-score filtering for Telegram job alerts."""

from __future__ import annotations

from app.models.alert import JobAlert
from app.schemas.job import JobSearchResult

DEFAULT_MIN_FIT_SCORE = 40
DEFAULT_MIN_FIT_SCORE_AUTO_SAVE = 55
ALLOWED_MIN_FIT_SCORES = frozenset({30, 40, 55, 70})


def resolve_default_min_fit_score(*, auto_save_enabled: bool) -> int:
    return DEFAULT_MIN_FIT_SCORE_AUTO_SAVE if auto_save_enabled else DEFAULT_MIN_FIT_SCORE


def job_fit_score(
    job: JobSearchResult,
    relevance_by_url: dict[str, int] | None = None,
) -> int:
    if job.match_score is not None:
        return job.match_score
    if relevance_by_url:
        return relevance_by_url.get(job.url, 0)
    return 0


def alert_min_fit_score(alert: JobAlert) -> int:
    value = getattr(alert, "min_fit_score", None)
    if value is None:
        return DEFAULT_MIN_FIT_SCORE
    return int(value)


def filter_jobs_by_min_fit_score(
    jobs: list[JobSearchResult],
    min_score: int,
    relevance_by_url: dict[str, int] | None = None,
) -> list[JobSearchResult]:
    return [
        job
        for job in jobs
        if job_fit_score(job, relevance_by_url) >= min_score
    ]
