"""
Save an external job listing as a user application.
"""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.repositories import application_repository as repo
from app.schemas.application import ApplicationCreate, ApplicationResponse
from app.schemas.job import JobSaveRequest
from app.services import resume_service
from app.services.ai_matching_service import match_job_to_resume
from app.services.application_service import create_application
from app.services.resume_parser_service import skills_from_json


def _build_notes(body: JobSaveRequest) -> str:
    description = (body.description or "").strip()
    if len(description) > 500:
        description = description[:499].rstrip() + "…"
    parts = [f"URL: {body.url.strip()}"]
    if description:
        parts.append("")
        parts.append(description)
    return "\n".join(parts)


def _resolve_match_fields(
    db: Session, user_id: int, body: JobSaveRequest
) -> tuple[int | None, list[str], list[str], str | None]:
    if body.match_score is not None:
        return (
            body.match_score,
            body.matched_skills,
            body.missing_skills,
            body.recommendation,
        )

    resume = resume_service.get_user_resume(db, user_id)
    if resume is None:
        return None, [], [], None

    resume_skills = skills_from_json(resume.extracted_skills)
    if not resume_skills:
        return None, [], [], None

    match = match_job_to_resume(
        title=body.title,
        description=body.description or "",
        tags=[],
        resume_skills=resume_skills,
        resume_text=resume.extracted_text,
    )
    return (
        match.match_score,
        match.matched_skills,
        match.missing_skills,
        match.recommendation,
    )


def save_job_as_application(
    db: Session, user_id: int, body: JobSaveRequest
) -> ApplicationResponse:
    duplicate = repo.find_duplicate_application(
        db,
        user_id=user_id,
        company=body.company.strip(),
        role=body.title.strip(),
        url=body.url.strip(),
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This job is already saved in your applications",
        )

    match_score, matched_skills, missing_skills, recommendation = _resolve_match_fields(
        db, user_id, body
    )

    payload = ApplicationCreate(
        company=body.company.strip(),
        role=body.title.strip(),
        location=body.location.strip(),
        salary=body.salary,
        source=(body.source or "Remotive").strip(),
        stage="saved",
        notes=_build_notes(body),
        match_score=match_score,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        recommendation=recommendation,
    )
    return create_application(db, user_id, payload)
