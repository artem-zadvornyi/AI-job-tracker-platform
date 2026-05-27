"""`GET /analytics` — real user analytics with period filtering."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.dependencies.auth import get_current_user
from app.dependencies.db import get_db
from app.models.user import User
from app.schemas.analytics import AnalyticsData, AnalyticsPeriod
from app.services import analytics_service

router = APIRouter(tags=["analytics"])


@router.get(
    "/analytics",
    response_model=AnalyticsData,
    response_model_by_alias=True,
    response_model_exclude_none=True,
    summary="Analytics payload",
)
def read_analytics(
    period: AnalyticsPeriod = Query(default="30d"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalyticsData:
    return analytics_service.get_analytics_data(db, user.id, period)
