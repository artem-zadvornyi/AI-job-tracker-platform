"""Job alert and sent notification models."""

from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class JobAlert(Base):
    __tablename__ = "job_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    keywords: Mapped[str] = mapped_column(Text, nullable=False)
    search_mode: Mapped[str] = mapped_column(String(64), nullable=False, default="everywhere_slovakia_priority")
    seniority: Mapped[str] = mapped_column(String(20), nullable=False, default="any")
    min_salary: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_currency: Mapped[str] = mapped_column(String(8), nullable=False, default="any")
    salary_period: Mapped[str] = mapped_column(String(16), nullable=False, default="any")
    include_unknown_salary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sources: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    frequency_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    delivery_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="instant")
    digest_hour: Mapped[str] = mapped_column(String(5), nullable=False, default="08:00")
    last_run_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_digest_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    auto_save_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    auto_save_min_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_fit_score: Mapped[int] = mapped_column(Integer, nullable=False, default=40)
    last_jobs_found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_jobs_sent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_auto_saved: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class SentJobNotification(Base):
    __tablename__ = "sent_job_notifications"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "alert_id",
            "job_url",
            name="uq_sent_job_notification",
        ),
    )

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
    job_url: Mapped[str] = mapped_column(String(2000), nullable=False)
    job_title: Mapped[str] = mapped_column(String(300), nullable=False)
    company: Mapped[str] = mapped_column(String(200), nullable=False)
    sent_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
