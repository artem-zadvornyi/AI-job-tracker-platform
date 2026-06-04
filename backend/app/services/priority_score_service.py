"""Application priority scoring for pipeline sorting."""

from __future__ import annotations

import re

from app.schemas.job import JobSearchResult
from app.services.ai_matching_service import _resume_has_senior_signals, _title_seniority_level

REMOTE_MARKERS = ("remote", "worldwide", "anywhere", "distributed", "wfh")
SLOVAKIA_MARKERS = ("slovakia", "bratislava", "kosice", "slovak")
EUROPE_MARKERS = ("europe", "eu", "berlin", "germany", "prague", "czech", "vienna", "austria")


def _parse_salary_value(salary: str | None, salary_min: float | None) -> float:
    if salary_min is not None and salary_min > 0:
        return float(salary_min)
    if not salary:
        return 0.0
    numbers = re.findall(r"[\d,]+", salary.replace(",", ""))
    if not numbers:
        return 0.0
    try:
        return float(numbers[0])
    except ValueError:
        return 0.0


def compute_priority_score(
    *,
    match_score: int | None,
    location: str,
    salary: str | None = None,
    salary_min: float | None = None,
    work_mode: str = "unknown",
    search_mode: str = "everywhere_slovakia_priority",
    role_title: str = "",
    resume_text: str = "",
    resume_skills: list[str] | None = None,
) -> int:
    """Higher is better. Range roughly 0–100."""
    score = float(match_score or 0) * 0.55

    seniority = _title_seniority_level(role_title)
    skills = resume_skills or []
    has_senior_signals = _resume_has_senior_signals(resume_text, skills)

    if seniority == "senior" and not has_senior_signals:
        score -= 12
    elif seniority in {"lead", "principal"} and not has_senior_signals:
        score -= 20
    elif seniority == "junior" and match_score and match_score >= 70:
        score += 6

    haystack = f"{location} {work_mode}".lower()
    if work_mode == "remote" or any(marker in haystack for marker in REMOTE_MARKERS):
        score += 18
    if any(marker in haystack for marker in SLOVAKIA_MARKERS):
        score += 14
    elif any(marker in haystack for marker in EUROPE_MARKERS):
        score += 10

    if "slovakia" in search_mode:
        if any(marker in haystack for marker in SLOVAKIA_MARKERS):
            score += 8
    elif "europe" in search_mode:
        if any(marker in haystack for marker in EUROPE_MARKERS):
            score += 6

    salary_value = _parse_salary_value(salary, salary_min)
    if salary_value >= 80_000:
        score += 12
    elif salary_value >= 50_000:
        score += 8
    elif salary_value >= 3000:
        score += 6

    return max(0, min(100, round(score)))


def priority_score_for_job(
    job: JobSearchResult,
    *,
    match_score: int | None = None,
    search_mode: str = "everywhere_slovakia_priority",
    resume_text: str = "",
    resume_skills: list[str] | None = None,
) -> int:
    return compute_priority_score(
        match_score=match_score if match_score is not None else job.match_score,
        location=job.location,
        salary=job.salary,
        salary_min=job.salary_min,
        work_mode=job.work_mode,
        search_mode=search_mode,
        role_title=job.title,
        resume_text=resume_text,
        resume_skills=resume_skills,
    )
