"""
Resume service — upload orchestration and response mapping.
"""

from __future__ import annotations

import datetime as dt

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.models.resume import Resume
from app.repositories import resume_repository as repo
from app.schemas.resume import ResumeResponse, ResumeUploadResponse
from app.services.resume_parser_service import (
    extract_skills,
    generate_summary,
    parse_pdf_bytes,
    parse_txt_bytes,
    skills_from_json,
    skills_to_json,
)


def _format_created_at(value: dt.datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=dt.timezone.utc)
    return value.astimezone(dt.timezone.utc).strftime("%b %d, %Y")


def to_response(row: Resume) -> ResumeResponse:
    return ResumeResponse(
        id=str(row.id),
        filename=row.filename,
        extracted_text=row.extracted_text,
        extracted_skills=skills_from_json(row.extracted_skills),
        summary=row.summary,
        created_at=_format_created_at(row.created_at),
    )


def get_user_resume(db: Session, user_id: int) -> Resume | None:
    return repo.get_user_resume(db, user_id)


def get_user_resume_response(db: Session, user_id: int) -> ResumeResponse | None:
    row = get_user_resume(db, user_id)
    return to_response(row) if row else None


async def upload_resume(
    db: Session, user_id: int, file: UploadFile
) -> ResumeUploadResponse:
    filename = (file.filename or "resume").strip()
    lower_name = filename.lower()

    if not (lower_name.endswith(".pdf") or lower_name.endswith(".txt")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF and TXT files are supported",
        )

    data = await file.read()
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )

    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be smaller than 5MB",
        )

    if lower_name.endswith(".pdf"):
        extracted_text = parse_pdf_bytes(data)
    else:
        extracted_text = parse_txt_bytes(data)

    if not extracted_text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not extract text from the uploaded file",
        )

    skills = extract_skills(extracted_text)
    summary = generate_summary(extracted_text, skills)

    row = repo.replace_user_resume(
        db,
        user_id=user_id,
        filename=filename,
        extracted_text=extracted_text,
        extracted_skills=skills_to_json(skills),
        summary=summary,
    )

    return ResumeUploadResponse(resume=to_response(row))
