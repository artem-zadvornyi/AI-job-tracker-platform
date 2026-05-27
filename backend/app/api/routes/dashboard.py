"""`GET /dashboard` — aggregated payload for the dashboard page."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies.auth import get_current_user
from app.dependencies.db import get_db
from app.models.user import User
from app.schemas.dashboard import DashboardData
from app.services import dashboard_service

router = APIRouter(tags=["dashboard"])


@router.get(
    "/dashboard",
    response_model=DashboardData,
    response_model_by_alias=True,
    response_model_exclude_none=True,
    summary="Aggregated dashboard data",
)
def read_dashboard(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardData:
    """Return stats, recent applications, activity feed, and upcoming interviews."""
    return dashboard_service.get_dashboard_data(db, user.id)
