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
    ApplicationUpdate,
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
