"""
Application service — business rules + response mapping.
"""

from __future__ import annotations

import datetime as dt

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.application import Application as ApplicationModel
from app.repositories import application_repository as repo
from app.schemas.application import (
    VALID_STAGES,
    ApplicationCreate,
    ApplicationResponse,
    ApplicationUpdate,
)
from app.services import resume_service
from app.services.ai_matching_service import match_job_to_resume
from app.services.resume_parser_service import skills_from_json


def _format_applied_at(value: dt.datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=dt.timezone.utc)
    return value.astimezone(dt.timezone.utc).strftime("%b %d, %Y")


def to_response(row: ApplicationModel, db: Session | None = None, user_id: int | None = None) -> ApplicationResponse:
    match_score = row.match_score
    matched_skills = skills_from_json(row.matched_skills)
    missing_skills = skills_from_json(row.missing_skills)
    recommendation = row.match_recommendation

    if db is not None and user_id is not None and match_score is None:
        resume = resume_service.get_user_resume(db, user_id)
        if resume is not None:
            resume_skills = skills_from_json(resume.extracted_skills)
            if resume_skills:
                match = match_job_to_resume(
                    title=row.role,
                    description=row.notes or "",
                    tags=[],
                    resume_skills=resume_skills,
                    resume_text=resume.extracted_text,
                )
                match_score = match.match_score
                matched_skills = match.matched_skills
                missing_skills = match.missing_skills
                recommendation = match.recommendation

    return ApplicationResponse(
        id=str(row.id),
        company=row.company,
        role=row.role,
        location=row.location,
        salary=row.salary,
        source=row.source,
        stage=row.stage,  # type: ignore[arg-type]
        notes=row.notes,
        applied_at=_format_applied_at(row.applied_at),
        match_score=match_score,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        recommendation=recommendation,
    )


def _validate_stage(stage: str) -> None:
    if stage not in VALID_STAGES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid stage '{stage}'. Must be one of: {', '.join(sorted(VALID_STAGES))}",
        )


def list_applications(db: Session, user_id: int) -> list[ApplicationResponse]:
    rows = repo.get_user_applications(db, user_id)
    return [to_response(row, db=db, user_id=user_id) for row in rows]


def create_application(
    db: Session, user_id: int, data: ApplicationCreate
) -> ApplicationResponse:
    _validate_stage(data.stage)
    row = repo.create_application(db, user_id, data)
    return to_response(row, db=db, user_id=user_id)


def update_application(
    db: Session, user_id: int, application_id: int, data: ApplicationUpdate
) -> ApplicationResponse:
    if data.stage is not None:
        _validate_stage(data.stage)

    row = repo.get_user_application(db, user_id, application_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found",
        )

    updated = repo.update_application(db, row, data)
    return to_response(updated, db=db, user_id=user_id)


def delete_application(db: Session, user_id: int, application_id: int) -> None:
    row = repo.get_user_application(db, user_id, application_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found",
        )
    repo.delete_application(db, row)
