"""Job alert CRUD and manual run routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.dependencies.auth import get_current_user
from app.dependencies.db import get_db
from app.models.user import User
from app.schemas.alert import (
    AlertPreviewResponse,
    AlertRunNowResponse,
    JobAlertCreate,
    JobAlertResponse,
    JobAlertUpdate,
)
from app.services import alert_preview_service, alert_scheduler, alert_service

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get(
    "",
    response_model=list[JobAlertResponse],
    response_model_by_alias=True,
    summary="List job alerts for the current user",
)
def list_alerts(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobAlertResponse]:
    return alert_service.list_alerts(db, user.id)


@router.post(
    "/preview",
    response_model=AlertPreviewResponse,
    response_model_by_alias=True,
    summary="Preview estimated results for alert filters",
)
def preview_alert(
    payload: JobAlertCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertPreviewResponse:
    return alert_preview_service.preview_alert(db, user.id, payload)


@router.post(
    "",
    response_model=JobAlertResponse,
    response_model_by_alias=True,
    status_code=status.HTTP_201_CREATED,
    summary="Create a job alert",
)
def create_alert(
    payload: JobAlertCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobAlertResponse:
    return alert_service.create_alert(db, user.id, payload)


@router.patch(
    "/{alert_id}",
    response_model=JobAlertResponse,
    response_model_by_alias=True,
    summary="Update a job alert",
)
def update_alert(
    alert_id: int,
    payload: JobAlertUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobAlertResponse:
    return alert_service.update_alert(db, user.id, alert_id, payload)


@router.delete(
    "/{alert_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a job alert",
)
def delete_alert(
    alert_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    alert_service.delete_alert(db, user.id, alert_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{alert_id}/run-now",
    response_model=AlertRunNowResponse,
    response_model_by_alias=True,
    summary="Run an alert immediately",
)
def run_alert_now(
    alert_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertRunNowResponse:
    alert = alert_service.get_alert(db, user.id, alert_id)
    return alert_scheduler.process_alert(db, alert, force=True)
