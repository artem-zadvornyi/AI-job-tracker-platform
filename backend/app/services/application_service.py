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
    VALID_APPLICATION_STATUSES,
    VALID_STAGES,
    ApplicationCreate,
    ApplicationResponse,
    ApplicationStatus,
    ApplicationStatusResponse,
    ApplicationUpdate,
    CoverLetterResponse,
)
from app.services import resume_service
from app.services.ai_matching_service import match_job_to_resume
from app.services.application_readiness_service import (
    ReadinessResult,
    can_evaluate_readiness,
    evaluate_application_readiness,
    format_status_label,
)
from app.services.application_status_service import (
    ensure_application_pipeline_status,
    resolve_application_status,
)
from app.services.application_tailoring_service import build_tailoring_insights
from app.services.cover_letter_service import generate_cover_letter as build_cover_letter_draft
from app.services.priority_score_service import compute_priority_score
from app.services.resume_parser_service import skills_from_json


def _format_applied_at(value: dt.datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=dt.timezone.utc)
    return value.astimezone(dt.timezone.utc).strftime("%b %d, %Y")


def _extract_description_from_notes(notes: str | None) -> str:
    if not notes:
        return ""
    parts = notes.split("\n\n", 1)
    return parts[1].strip() if len(parts) > 1 else ""


def _coarse_stage(application_status: str) -> str:
    if application_status in VALID_STAGES:
        return application_status
    return "saved"


def _set_pipeline_status(
    row: ApplicationModel,
    *,
    application_status: str,
    status_reason: str,
) -> None:
    row.application_status = application_status
    row.status_reason = status_reason
    row.stage = _coarse_stage(application_status)


def apply_readiness_to_application(db: Session, row: ApplicationModel) -> ReadinessResult:
    if not can_evaluate_readiness(resolve_application_status(row)):
        return ReadinessResult(
            status=resolve_application_status(row),
            reason=row.status_reason or "",
        )

    result = evaluate_application_readiness(row)
    _set_pipeline_status(
        row,
        application_status=result.status,
        status_reason=result.reason,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return result


def to_response(row: ApplicationModel, db: Session | None = None, user_id: int | None = None) -> ApplicationResponse:
    match_score = row.match_score
    matched_skills = skills_from_json(row.matched_skills)
    missing_skills = skills_from_json(row.missing_skills)
    strengths = skills_from_json(row.strengths)
    recommendation = row.match_recommendation
    application_status = resolve_application_status(row)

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
        stage=_coarse_stage(application_status),  # type: ignore[arg-type]
        application_status=application_status,  # type: ignore[arg-type]
        status_reason=row.status_reason,
        notes=row.notes,
        applied_at=_format_applied_at(row.applied_at),
        match_score=match_score,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        recommendation=recommendation,
        strengths=strengths,
        match_explanation=row.match_explanation,
        priority_score=row.priority_score,
        auto_saved=bool(row.auto_saved),
        job_url=row.job_url,
        cover_letter_short=row.cover_letter_short,
        cover_letter_full=row.cover_letter_full,
    )


def _validate_stage(stage: str) -> None:
    if stage not in VALID_STAGES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid stage '{stage}'. Must be one of: {', '.join(sorted(VALID_STAGES))}",
        )


def _validate_application_status(application_status: str) -> None:
    if application_status not in VALID_APPLICATION_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid application status '{application_status}'. "
                f"Must be one of: {', '.join(sorted(VALID_APPLICATION_STATUSES))}"
            ),
        )


def _status_response(row: ApplicationModel) -> ApplicationStatusResponse:
    application_status = resolve_application_status(row)
    reason = row.status_reason or format_status_label(application_status)
    return ApplicationStatusResponse(
        application_status=application_status,  # type: ignore[arg-type]
        status_reason=reason,
        message=f"Status: {format_status_label(application_status)}",
    )


def _enrich_create_payload(
    db: Session, user_id: int, data: ApplicationCreate
) -> ApplicationCreate:
    if data.match_explanation and data.priority_score is not None:
        return data

    resume = resume_service.get_user_resume(db, user_id)
    resume_skills: list[str] = []
    resume_text = ""
    if resume is not None:
        resume_skills = skills_from_json(resume.extracted_skills)
        resume_text = resume.extracted_text or ""

    tailoring = build_tailoring_insights(
        title=data.role,
        description=_extract_description_from_notes(data.notes),
        tags=[],
        resume_skills=resume_skills,
        resume_text=resume_text,
        preset_match_score=data.match_score,
        preset_matched=data.matched_skills,
        preset_missing=data.missing_skills,
        preset_recommendation=data.recommendation,
    )

    priority = data.priority_score
    if priority is None:
        priority = compute_priority_score(
            match_score=tailoring.match_score,
            location=data.location,
            salary=data.salary,
            role_title=data.role,
            resume_text=resume_text,
            resume_skills=resume_skills,
        )

    return data.model_copy(
        update={
            "match_score": tailoring.match_score if data.match_score is None else data.match_score,
            "matched_skills": tailoring.matched_skills or data.matched_skills,
            "missing_skills": tailoring.missing_skills or data.missing_skills,
            "recommendation": tailoring.recommendation or data.recommendation,
            "strengths": tailoring.strengths or data.strengths,
            "match_explanation": tailoring.match_explanation or data.match_explanation,
            "priority_score": priority,
        }
    )


def prepare_user_application_rows(db: Session, user_id: int) -> list[ApplicationModel]:
    """Load applications and normalize pipeline status (persists backfills)."""
    rows = repo.get_user_applications(db, user_id)
    changed = False
    for row in rows:
        if ensure_application_pipeline_status(db, row, evaluate_readiness=True):
            changed = True
    if changed:
        db.commit()
        for row in rows:
            db.refresh(row)
    return rows


def list_applications(db: Session, user_id: int) -> list[ApplicationResponse]:
    rows = prepare_user_application_rows(db, user_id)
    return [to_response(row, db=db, user_id=user_id) for row in rows]


def create_application(
    db: Session, user_id: int, data: ApplicationCreate
) -> ApplicationResponse:
    _validate_stage(data.stage)
    _validate_application_status(data.application_status)
    enriched = _enrich_create_payload(db, user_id, data)
    enriched = enriched.model_copy(
        update={
            "stage": _coarse_stage(enriched.application_status),
        }
    )
    row = repo.create_application(db, user_id, enriched)
    apply_readiness_to_application(db, row)
    return to_response(row, db=db, user_id=user_id)


def update_application(
    db: Session, user_id: int, application_id: int, data: ApplicationUpdate
) -> ApplicationResponse:
    if data.stage is not None:
        _validate_stage(data.stage)
    if data.application_status is not None:
        _validate_application_status(data.application_status)

    row = repo.get_user_application(db, user_id, application_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found",
        )

    updates = data.model_dump(exclude_unset=True)
    if "application_status" in updates and updates["application_status"] is not None:
        updates["stage"] = _coarse_stage(updates["application_status"])
    elif "stage" in updates and updates["stage"] is not None:
        if can_evaluate_readiness(updates["stage"]):
            updates["application_status"] = updates["stage"]

    updated = repo.update_application(
        db,
        row,
        ApplicationUpdate.model_validate(updates),
    )
    return to_response(updated, db=db, user_id=user_id)


def delete_application(db: Session, user_id: int, application_id: int) -> None:
    row = repo.get_user_application(db, user_id, application_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found",
        )
    repo.delete_application(db, row)


def evaluate_application(
    db: Session, user_id: int, application_id: int
) -> ApplicationStatusResponse:
    row = repo.get_user_application(db, user_id, application_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found",
        )

    apply_readiness_to_application(db, row)
    return _status_response(row)


def _mark_status(
    db: Session,
    user_id: int,
    application_id: int,
    *,
    application_status: ApplicationStatus,
    status_reason: str,
) -> ApplicationStatusResponse:
    row = repo.get_user_application(db, user_id, application_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found",
        )

    _set_pipeline_status(
        row,
        application_status=application_status,
        status_reason=status_reason,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _status_response(row)


def mark_applied(db: Session, user_id: int, application_id: int) -> ApplicationStatusResponse:
    return _mark_status(
        db,
        user_id,
        application_id,
        application_status="applied",
        status_reason="Marked as applied",
    )


def mark_interview(db: Session, user_id: int, application_id: int) -> ApplicationStatusResponse:
    return _mark_status(
        db,
        user_id,
        application_id,
        application_status="interview",
        status_reason="Interview scheduled",
    )


def mark_offer(db: Session, user_id: int, application_id: int) -> ApplicationStatusResponse:
    return _mark_status(
        db,
        user_id,
        application_id,
        application_status="offer",
        status_reason="Offer received",
    )


def mark_rejected(db: Session, user_id: int, application_id: int) -> ApplicationStatusResponse:
    return _mark_status(
        db,
        user_id,
        application_id,
        application_status="rejected",
        status_reason="Marked as rejected",
    )


def generate_cover_letter(
    db: Session, user_id: int, application_id: int
) -> CoverLetterResponse:
    row = repo.get_user_application(db, user_id, application_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found",
        )

    resume = resume_service.get_user_resume(db, user_id)
    resume_text = resume.extracted_text if resume is not None else ""
    matched = skills_from_json(row.matched_skills)
    missing = skills_from_json(row.missing_skills)
    strengths = skills_from_json(row.strengths)
    description = _extract_description_from_notes(row.notes)

    draft = build_cover_letter_draft(
        company=row.company,
        role=row.role,
        description=description,
        resume_text=resume_text,
        matched_skills=matched,
        missing_skills=missing,
        strengths=strengths,
    )

    row.cover_letter_short = draft.short
    row.cover_letter_full = draft.full
    db.add(row)
    db.commit()
    db.refresh(row)

    apply_readiness_to_application(db, row)

    return CoverLetterResponse(
        cover_letter_short=draft.short,
        cover_letter_full=draft.full,
    )
