"""Telegram connection routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.dependencies.auth import get_current_user
from app.dependencies.db import get_db
from app.models.user import User
from app.schemas.alert import TelegramConnectStartResponse, TelegramConnectStatusResponse
from app.services import telegram_service

router = APIRouter(prefix="/telegram", tags=["telegram"])


@router.post(
    "/connect/start",
    response_model=TelegramConnectStartResponse,
    response_model_by_alias=True,
    summary="Start Telegram account linking",
)
def start_connect(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TelegramConnectStartResponse:
    return telegram_service.start_telegram_connect(db, user.id)


@router.get(
    "/connect/status",
    response_model=TelegramConnectStatusResponse,
    response_model_by_alias=True,
    summary="Get Telegram connection status",
)
def connect_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TelegramConnectStatusResponse:
    return telegram_service.get_telegram_connect_status(db, user.id)


@router.delete(
    "/connect/disconnect",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Disconnect Telegram account",
)
def disconnect(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    telegram_service.disconnect_telegram(db, user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
