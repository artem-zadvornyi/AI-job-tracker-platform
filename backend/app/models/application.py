"""
SQLAlchemy Application model.

Each row belongs to exactly one user. All CRUD queries must filter by
user_id so users never see or mutate another account's pipeline.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

VALID_STAGES = ("saved", "applied", "interview", "offer", "rejected")

APPLICATION_STATUSES = (
    "saved",
    "needs_resume_update",
    "needs_cover_letter",
    "ready_to_apply",
    "applied",
    "interview",
    "offer",
    "rejected",
)


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )

    company: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(200), nullable=False)
    location: Mapped[str] = mapped_column(String(200), nullable=False)
    salary: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source: Mapped[str | None] = mapped_column(String(100), nullable=True)
    stage: Mapped[str] = mapped_column(String(20), nullable=False, default="saved")
    application_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="saved", index=True
    )
    status_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    match_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    matched_skills: Mapped[str | None] = mapped_column(Text, nullable=True)
    missing_skills: Mapped[str | None] = mapped_column(Text, nullable=True)
    match_recommendation: Mapped[str | None] = mapped_column(String(500), nullable=True)
    strengths: Mapped[str | None] = mapped_column(Text, nullable=True)
    match_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    cover_letter_short: Mapped[str | None] = mapped_column(Text, nullable=True)
    cover_letter_full: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority_score: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    auto_saved: Mapped[bool] = mapped_column(nullable=False, default=False)
    job_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)

    applied_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
