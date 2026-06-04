"""
Attach resume match scores to job search results and composite ranking.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.schemas.job import JobSearchResult
from app.services import resume_service
from app.services.ai_matching_service import match_job_to_resume
from app.services.resume_parser_service import skills_from_json


def _composite_score(job: JobSearchResult, relevance: int) -> float:
    """Resume match cannot outweigh keyword relevance within the filtered set."""
    match = float(job.match_score or 0)
    return match * 0.25 + float(relevance) * 0.75


def attach_resume_matches(
    db: Session,
    user_id: int,
    jobs: list[JobSearchResult],
    relevance_by_url: dict[str, int] | None = None,
) -> list[JobSearchResult]:
    relevance_by_url = relevance_by_url or {}
    resume = resume_service.get_user_resume(db, user_id)
    if resume is None or not jobs:
        if relevance_by_url:
            return sorted(
                jobs,
                key=lambda item: relevance_by_url.get(item.url, 0),
                reverse=True,
            )
        return jobs

    resume_skills = skills_from_json(resume.extracted_skills)
    if not resume_skills:
        return sorted(
            jobs,
            key=lambda item: relevance_by_url.get(item.url, 0),
            reverse=True,
        )

    enriched: list[JobSearchResult] = []
    for job in jobs:
        match = match_job_to_resume(
            title=job.title,
            description=job.description,
            tags=job.tags,
            resume_skills=resume_skills,
            resume_text=resume.extracted_text,
        )
        enriched.append(
            job.model_copy(
                update={
                    "match_score": match.match_score,
                    "matched_skills": match.matched_skills,
                    "missing_skills": match.missing_skills,
                    "skills_total": match.skills_total,
                    "skills_matched_count": match.skills_matched_count,
                    "match_explanation": match.score_explanation or None,
                    "recommendation": match.recommendation,
                }
            )
        )

    enriched.sort(
        key=lambda item: _composite_score(
            item, relevance_by_url.get(item.url, 0)
        ),
        reverse=True,
    )
    return enriched


