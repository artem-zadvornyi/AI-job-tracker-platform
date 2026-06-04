"""Pending Telegram alert actions (save / dismiss from inline buttons)."""

from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class TelegramAlertAction(Base):
    __tablename__ = "telegram_alert_actions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    alert_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("job_alerts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    job_payload: Mapped[str] = mapped_column(Text, nullable=False)
    job_url: Mapped[str] = mapped_column(String(2000), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
