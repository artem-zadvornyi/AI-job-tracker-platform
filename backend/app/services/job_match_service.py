"""
Attach resume match scores to job search results.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.schemas.job import JobSearchResult
from app.services import resume_service
from app.services.ai_matching_service import match_job_to_resume
from app.services.resume_parser_service import skills_from_json


def attach_resume_matches(
    db: Session, user_id: int, jobs: list[JobSearchResult]
) -> list[JobSearchResult]:
    resume = resume_service.get_user_resume(db, user_id)
    if resume is None or not jobs:
        return jobs

    resume_skills = skills_from_json(resume.extracted_skills)
    if not resume_skills:
        return jobs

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
                    "recommendation": match.recommendation,
                }
            )
        )

    enriched.sort(
        key=lambda item: (item.match_score is not None, item.match_score or 0),
        reverse=True,
    )
    return enriched
