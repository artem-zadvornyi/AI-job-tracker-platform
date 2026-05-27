"""Resume upload and profile routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.orm import Session

from app.dependencies.auth import get_current_user
from app.dependencies.db import get_db
from app.models.user import User
from app.schemas.resume import ResumeResponse, ResumeUploadResponse
from app.services import resume_service

router = APIRouter(tags=["resumes"])


@router.get(
    "/resumes/me",
    response_model=ResumeResponse | None,
    response_model_by_alias=True,
    response_model_exclude_none=True,
    summary="Get the current user's resume",
)
def get_my_resume(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeResponse | None:
    return resume_service.get_user_resume_response(db, user.id)


@router.post(
    "/resumes/upload",
    response_model=ResumeUploadResponse,
    response_model_by_alias=True,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a PDF or TXT resume",
)
async def upload_resume(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeUploadResponse:
    return await resume_service.upload_resume(db, user.id, file)
