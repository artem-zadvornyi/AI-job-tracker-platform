"""Save job as application with tailoring and priority scoring."""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.repositories import application_repository as repo
from app.schemas.application import ApplicationCreate, ApplicationResponse
from app.schemas.job import JobSaveRequest
from app.services import resume_service
from app.services.application_service import create_application
from app.services.application_tailoring_service import build_tailoring_insights
from app.services.priority_score_service import compute_priority_score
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


def save_job_as_application(
    db: Session,
    user_id: int,
    body: JobSaveRequest,
    *,
    auto_saved: bool = False,
    search_mode: str = "everywhere_slovakia_priority",
    skip_duplicate: bool = False,
) -> ApplicationResponse | None:
    duplicate = repo.find_duplicate_application(
        db,
        user_id=user_id,
        company=body.company.strip(),
        role=body.title.strip(),
        url=body.url.strip(),
    )
    if duplicate is not None:
        if skip_duplicate:
            return None
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This job is already saved in your applications",
        )

    resume = resume_service.get_user_resume(db, user_id)
    resume_skills: list[str] = []
    resume_text = ""
    if resume is not None:
        resume_skills = skills_from_json(resume.extracted_skills)
        resume_text = resume.extracted_text or ""

    tailoring = build_tailoring_insights(
        title=body.title,
        description=body.description or "",
        tags=[],
        resume_skills=resume_skills,
        resume_text=resume_text,
        preset_match_score=body.match_score,
        preset_matched=body.matched_skills,
        preset_missing=body.missing_skills,
        preset_recommendation=body.recommendation,
    )

    priority = compute_priority_score(
        match_score=tailoring.match_score,
        location=body.location,
        salary=body.salary,
        search_mode=search_mode,
        role_title=body.title,
        resume_text=resume_text,
        resume_skills=resume_skills,
    )

    payload = ApplicationCreate(
        company=body.company.strip(),
        role=body.title.strip(),
        location=body.location.strip(),
        salary=body.salary,
        source=(body.source or "Remotive").strip(),
        stage="saved",
        notes=_build_notes(body),
        match_score=tailoring.match_score,
        matched_skills=tailoring.matched_skills,
        missing_skills=tailoring.missing_skills,
        recommendation=tailoring.recommendation,
        strengths=tailoring.strengths,
        match_explanation=tailoring.match_explanation,
        priority_score=priority,
        auto_saved=auto_saved,
        job_url=body.url.strip(),
    )
    return create_application(db, user_id, payload)
