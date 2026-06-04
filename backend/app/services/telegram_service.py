"""Telegram connection and verification helpers."""

from __future__ import annotations

import secrets
import string

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.telegram import TelegramConnection
from app.schemas.alert import (
    TelegramConnectStartResponse,
    TelegramConnectStatusResponse,
)

CODE_ALPHABET = string.ascii_uppercase + string.digits
CODE_LENGTH = 8


def _generate_verification_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def _bot_username() -> str | None:
    username = settings.TELEGRAM_BOT_USERNAME.strip()
    return username or None


def bot_is_configured() -> bool:
    return bool(settings.TELEGRAM_BOT_TOKEN.strip())


def start_telegram_connect(db: Session, user_id: int) -> TelegramConnectStartResponse:
    if not bot_is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Telegram bot is not configured on this server.",
        )

    connection = db.query(TelegramConnection).filter(TelegramConnection.user_id == user_id).first()
    bot_username = _bot_username()
    bot_handle = f"@{bot_username}" if bot_username else "the bot"

    if connection is not None and connection.is_verified:
        connection.notifications_enabled = True
        db.commit()
        return TelegramConnectStartResponse(
            verification_code="",
            bot_username=bot_username,
            instructions=f"Telegram is already linked. Open {bot_handle} and use /status to check notifications.",
        )

    code = _generate_verification_code()

    if connection is None:
        connection = TelegramConnection(
            user_id=user_id,
            verification_code=code,
            is_verified=False,
            notifications_enabled=True,
        )
        db.add(connection)
    else:
        connection.verification_code = code
        connection.is_verified = False
        connection.telegram_chat_id = None
        connection.telegram_username = None

    db.commit()
    db.refresh(connection)

    bot_username = _bot_username()
    bot_handle = f"@{bot_username}" if bot_username else "the bot"
    return TelegramConnectStartResponse(
        verification_code=code,
        bot_username=bot_username,
        instructions=(
            f"Open {bot_handle} in Telegram and send: /start {code}"
        ),
    )


def get_telegram_connect_status(db: Session, user_id: int) -> TelegramConnectStatusResponse:
    connection = db.query(TelegramConnection).filter(TelegramConnection.user_id == user_id).first()
    bot_username = _bot_username()
    configured = bot_is_configured()

    if connection is None:
        return TelegramConnectStatusResponse(
            connected=False,
            verified=False,
            notifications_enabled=False,
            bot_configured=configured,
            bot_username=bot_username,
        )

    return TelegramConnectStatusResponse(
        connected=connection.is_verified,
        verified=connection.is_verified,
        notifications_enabled=connection.notifications_enabled,
        telegram_username=connection.telegram_username,
        bot_configured=configured,
        bot_username=bot_username,
        pending_verification_code=(
            connection.verification_code if not connection.is_verified else None
        ),
    )


def disconnect_telegram(db: Session, user_id: int) -> None:
    connection = db.query(TelegramConnection).filter(TelegramConnection.user_id == user_id).first()
    if connection is None:
        return
    db.delete(connection)
    db.commit()


def verify_telegram_code(
    db: Session,
    *,
    code: str,
    chat_id: str,
    username: str | None,
) -> TelegramConnection | None:
    normalized = code.strip().upper()
    if not normalized:
        return None

    connection = (
        db.query(TelegramConnection)
        .filter(TelegramConnection.verification_code == normalized)
        .first()
    )
    if connection is None:
        return None

    connection.telegram_chat_id = chat_id
    connection.telegram_username = username
    connection.is_verified = True
    connection.verification_code = None
    connection.notifications_enabled = True
    db.commit()
    db.refresh(connection)
    return connection


def get_verified_connection(db: Session, user_id: int) -> TelegramConnection | None:
    return (
        db.query(TelegramConnection)
        .filter(
            TelegramConnection.user_id == user_id,
            TelegramConnection.is_verified.is_(True),
            TelegramConnection.notifications_enabled.is_(True),
            TelegramConnection.telegram_chat_id.isnot(None),
        )
        .first()
    )


def get_connection_by_chat_id(db: Session, chat_id: str) -> TelegramConnection | None:
    return (
        db.query(TelegramConnection)
        .filter(TelegramConnection.telegram_chat_id == chat_id)
        .first()
    )


def disable_notifications(db: Session, chat_id: str) -> bool:
    connection = get_connection_by_chat_id(db, chat_id)
    if connection is None:
        return False
    connection.notifications_enabled = False
    db.commit()
    return True


def enable_notifications(db: Session, chat_id: str) -> bool:
    connection = get_connection_by_chat_id(db, chat_id)
    if connection is None or not connection.is_verified:
        return False
    connection.notifications_enabled = True
    db.commit()
    return True
