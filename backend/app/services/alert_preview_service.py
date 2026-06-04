"""Preview alert search results before saving an alert."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.schemas.alert import AlertPreviewResponse, JobAlertCreate
from app.schemas.job import JobSearchResult
from app.services import job_match_service, job_search_service, resume_service
from app.services.ai_matching_service import _resume_has_senior_signals, _title_seniority_level
from app.services.resume_parser_service import skills_from_json


def _build_warnings(
    *,
    estimated_count: int,
    sample_jobs: list[JobSearchResult],
    resume_text: str,
    resume_skills: list[str],
) -> list[str]:
    warnings: list[str] = []
    if estimated_count == 0:
        warnings.append("Very strict filters may return few jobs — try broader keywords or sources.")
    elif estimated_count < 3:
        warnings.append("Very strict filters may return few jobs.")

    if resume_skills and not _resume_has_senior_signals(resume_text, resume_skills):
        senior_samples = [
            job
            for job in sample_jobs
            if _title_seniority_level(job.title) in {"senior", "lead", "principal"}
        ]
        if senior_samples:
            warnings.append(
                "Senior roles may be penalized for your profile — fit scores are capped when your resume lacks senior signals."
            )

    return warnings


def preview_alert(
    db: Session,
    user_id: int,
    payload: JobAlertCreate,
) -> AlertPreviewResponse:
    keywords = [kw.strip() for kw in payload.keywords if kw.strip()]
    sources = payload.sources or []
    keywords_param = "|".join(keywords)

    response = job_search_service.search_jobs(
        keywords=keywords_param,
        search_mode=payload.search_mode,
        seniority=payload.seniority,
        min_salary=payload.min_salary,
        salary_currency=payload.salary_currency,
        salary_period=payload.salary_period,
        include_unknown_salary=payload.include_unknown_salary,
        sources=",".join(sources) if sources else None,
        source_preset="all",
    )

    enriched = job_match_service.attach_resume_matches(
        db,
        user_id,
        response.results,
        response.relevance_by_url or {},
    )

    sample = enriched[:3]

    resume = resume_service.get_user_resume(db, user_id)
    resume_skills: list[str] = []
    resume_text = ""
    if resume is not None:
        resume_skills = skills_from_json(resume.extracted_skills)
        resume_text = resume.extracted_text or ""

    warnings = _build_warnings(
        estimated_count=len(enriched),
        sample_jobs=sample,
        resume_text=resume_text,
        resume_skills=resume_skills,
    )

    return AlertPreviewResponse(
        estimated_count=len(enriched),
        sample_jobs=sample,
        warnings=warnings,
    )
