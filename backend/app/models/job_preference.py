"""User job preferences: dismissed listings and hidden companies."""

from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class DismissedJob(Base):
    __tablename__ = "dismissed_jobs"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "job_url_normalized",
            name="uq_dismissed_jobs_user_url",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    job_url: Mapped[str] = mapped_column(String(2000), nullable=False)
    job_url_normalized: Mapped[str] = mapped_column(String(2000), nullable=False, index=True)
    job_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    company: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class HiddenCompany(Base):
    __tablename__ = "hidden_companies"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "company_normalized",
            name="uq_hidden_companies_user_company",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    company: Mapped[str] = mapped_column(String(200), nullable=False)
    company_normalized: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
