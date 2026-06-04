"""Telegram HTML formatting for job alert notifications."""

from __future__ import annotations

import html
from typing import Iterable

from app.schemas.job import JobSearchResult
from app.services.salary_normalizer import format_job_salary_display

MAX_JOBS_INSTANT = 5
MAX_JOBS_DIGEST = 20


def escape_html(text: str) -> str:
    return html.escape(text, quote=False)


def format_salary(job: JobSearchResult) -> str:
    return format_job_salary_display(
        salary=job.salary,
        salary_raw=job.salary_raw,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        currency=job.currency,
        salary_period=job.salary_period or "unknown",
    )


def fit_score(job: JobSearchResult, relevance_by_url: dict[str, int] | None = None) -> int:
    """Resume match score when available, otherwise keyword relevance."""
    if job.match_score is not None:
        return job.match_score
    if relevance_by_url:
        return relevance_by_url.get(job.url, 0)
    return 0


def fit_quality_label(score: int) -> str:
    if score >= 80:
        return "Strong match"
    if score >= 60:
        return "Good match"
    if score >= 40:
        return "Possible match"
    return "Low match"


def _skills_block(
    *,
    matched: list[str],
    missing: list[str],
    max_each: int = 8,
) -> str:
    lines: list[str] = []
    if matched:
        lines.append("<b>Matched:</b>")
        for skill in matched[:max_each]:
            lines.append(f"✅ {escape_html(skill)}")
    if missing:
        lines.append("<b>Missing:</b>")
        for skill in missing[:max_each]:
            lines.append(f"⚠ {escape_html(skill)}")
    return "\n".join(lines)


def format_job_detail_html(
    job: JobSearchResult,
    *,
    alert_name: str,
    relevance_by_url: dict[str, int] | None = None,
) -> str:
    salary = escape_html(format_salary(job))
    score = fit_score(job, relevance_by_url)
    quality = fit_quality_label(score)
    skills = _skills_block(
        matched=job.matched_skills or [],
        missing=job.missing_skills or [],
    )
    skills_block = f"\n\n{skills}" if skills else ""

    return (
        f"🚀 <b>{escape_html(job.title)}</b>\n"
        f"Alert: {escape_html(alert_name)}\n\n"
        f"{escape_html(job.company)}\n"
        f"{escape_html(job.location)}\n"
        f"{escape_html(job.source)}\n"
        f"<i>Salary:</i> {salary}\n\n"
        f"<b>Fit score:</b> {score}% · <i>{escape_html(quality)}</i>"
        f"{skills_block}\n\n"
        f'<a href="{escape_html(job.url)}">Open job</a>'
    )


def format_summary_line(
    job: JobSearchResult,
    index: int,
    *,
    relevance_by_url: dict[str, int] | None = None,
    include_salary: bool = True,
    include_job_link: bool = True,
) -> str:
    score = fit_score(job, relevance_by_url)
    quality = fit_quality_label(score)
    salary = format_salary(job)
    salary_part = ""
    if include_salary and salary != "Salary not listed":
        salary_part = f" · {escape_html(salary)}"
    link_part = ""
    if include_job_link:
        link_part = f'\n   <a href="{escape_html(job.url)}">Open job</a>'
    return (
        f"{index}. <b>{escape_html(job.title)}</b> — {escape_html(job.company)}\n"
        f"   {score}% · {escape_html(quality)}{salary_part}{link_part}"
    )


def format_instant_summary_html(
    jobs: Iterable[JobSearchResult],
    *,
    alert_name: str,
    relevance_by_url: dict[str, int] | None = None,
) -> str:
    job_list = list(jobs)
    count = len(job_list)
    header = f"🚀 <b>{count} new job{'s' if count != 1 else ''} found</b>"
    lines = [
        header,
        f"Alert: {escape_html(alert_name)}",
        "Detailed cards with Save / Dismiss follow below.",
        "",
    ]
    for index, job in enumerate(job_list, start=1):
        lines.append(
            format_summary_line(job, index, relevance_by_url=relevance_by_url)
        )
    return "\n".join(lines)


def format_digest_html(
    jobs: Iterable[JobSearchResult],
    *,
    alert_name: str,
    relevance_by_url: dict[str, int] | None = None,
) -> str:
    job_list = list(jobs)
    count = len(job_list)
    header = f"🚀 <b>{count} new job{'s' if count != 1 else ''} found</b>"
    lines = [header, f"Daily digest · {escape_html(alert_name)}", ""]
    for index, job in enumerate(job_list, start=1):
        lines.append(
            format_summary_line(
                job,
                index,
                relevance_by_url=relevance_by_url,
                include_job_link=True,
            )
        )
    return "\n".join(lines)
