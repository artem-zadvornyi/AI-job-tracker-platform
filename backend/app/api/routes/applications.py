"""Applications CRUD — user-scoped pipeline management."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.dependencies.auth import get_current_user
from app.dependencies.db import get_db
from app.models.user import User
from app.schemas.application import (
    ApplicationCreate,
    ApplicationResponse,
    ApplicationStatusResponse,
    ApplicationUpdate,
    CoverLetterResponse,
)
from app.services import application_service

router = APIRouter(tags=["applications"])


@router.get(
    "/applications",
    response_model=list[ApplicationResponse],
    response_model_by_alias=True,
    response_model_exclude_none=True,
    summary="List all applications for the current user",
)
def list_applications(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApplicationResponse]:
    return application_service.list_applications(db, user.id)


@router.post(
    "/applications",
    response_model=ApplicationResponse,
    response_model_by_alias=True,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new application",
)
def create_application(
    payload: ApplicationCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationResponse:
    return application_service.create_application(db, user.id, payload)


@router.patch(
    "/applications/{application_id}",
    response_model=ApplicationResponse,
    response_model_by_alias=True,
    response_model_exclude_none=True,
    summary="Update an application",
)
def update_application(
    application_id: int,
    payload: ApplicationUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationResponse:
    return application_service.update_application(
        db, user.id, application_id, payload
    )


@router.delete(
    "/applications/{application_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an application",
)
def delete_application(
    application_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    application_service.delete_application(db, user.id, application_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/applications/{application_id}/generate-cover-letter",
    response_model=CoverLetterResponse,
    response_model_by_alias=True,
    summary="Generate cover letter drafts for an application",
)
def generate_cover_letter(
    application_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CoverLetterResponse:
    return application_service.generate_cover_letter(db, user.id, application_id)


@router.post(
    "/applications/{application_id}/evaluate",
    response_model=ApplicationStatusResponse,
    response_model_by_alias=True,
    summary="Evaluate application readiness",
)
def evaluate_application(
    application_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationStatusResponse:
    return application_service.evaluate_application(db, user.id, application_id)


@router.post(
    "/applications/{application_id}/mark-applied",
    response_model=ApplicationStatusResponse,
    response_model_by_alias=True,
    summary="Mark application as applied",
)
def mark_applied(
    application_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationStatusResponse:
    return application_service.mark_applied(db, user.id, application_id)


@router.post(
    "/applications/{application_id}/mark-interview",
    response_model=ApplicationStatusResponse,
    response_model_by_alias=True,
    summary="Mark application as interview",
)
def mark_interview(
    application_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationStatusResponse:
    return application_service.mark_interview(db, user.id, application_id)


@router.post(
    "/applications/{application_id}/mark-offer",
    response_model=ApplicationStatusResponse,
    response_model_by_alias=True,
    summary="Mark application as offer",
)
def mark_offer(
    application_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationStatusResponse:
    return application_service.mark_offer(db, user.id, application_id)


@router.post(
    "/applications/{application_id}/mark-rejected",
    response_model=ApplicationStatusResponse,
    response_model_by_alias=True,
    summary="Mark application as rejected",
)
def mark_rejected(
    application_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationStatusResponse:
    return application_service.mark_rejected(db, user.id, application_id)
