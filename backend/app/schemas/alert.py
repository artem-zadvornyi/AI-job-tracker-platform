"""Job alert and Telegram connection schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import Field

from app.schemas.base import CamelModel
from app.schemas.job import JobSearchResult, SearchMode, Seniority, SalaryCurrency, SalaryPeriod

AlertFrequency = Literal[15, 30, 60, 120, 360, 720, 1440]
AlertDeliveryMode = Literal["instant", "digest"]
DigestHour = Literal["08:00", "12:00", "18:00"]
AutoSaveMinScore = Literal[80, 85, 90]
MinFitScore = Literal[30, 40, 55, 70]


class TelegramConnectStartResponse(CamelModel):
    verification_code: str
    bot_username: str | None = None
    expires_in_minutes: int = 30
    instructions: str


class TelegramConnectStatusResponse(CamelModel):
    connected: bool
    verified: bool
    notifications_enabled: bool = True
    telegram_username: str | None = None
    bot_configured: bool
    bot_username: str | None = None
    pending_verification_code: str | None = None


class JobAlertCreate(CamelModel):
    name: str = Field(min_length=1, max_length=200)
    keywords: list[str] = Field(min_length=1, max_length=12)
    search_mode: SearchMode = "everywhere_slovakia_priority"
    seniority: Seniority = "any"
    min_salary: Optional[float] = Field(default=None, ge=0)
    salary_currency: SalaryCurrency = "any"
    salary_period: SalaryPeriod = "any"
    include_unknown_salary: bool = True
    sources: list[str] = Field(default_factory=list)
    is_active: bool = True
    frequency_minutes: int = Field(default=60, ge=15, le=1440)
    delivery_mode: AlertDeliveryMode = "instant"
    digest_hour: DigestHour = "08:00"
    auto_save_enabled: bool = False
    auto_save_min_score: Optional[AutoSaveMinScore] = None
    min_fit_score: Optional[MinFitScore] = None


class JobAlertUpdate(CamelModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    keywords: Optional[list[str]] = Field(default=None, min_length=1, max_length=12)
    search_mode: Optional[SearchMode] = None
    seniority: Optional[Seniority] = None
    min_salary: Optional[float] = Field(default=None, ge=0)
    salary_currency: Optional[SalaryCurrency] = None
    salary_period: Optional[SalaryPeriod] = None
    include_unknown_salary: Optional[bool] = None
    sources: Optional[list[str]] = None
    is_active: Optional[bool] = None
    frequency_minutes: Optional[int] = Field(default=None, ge=15, le=1440)
    delivery_mode: Optional[AlertDeliveryMode] = None
    digest_hour: Optional[DigestHour] = None
    auto_save_enabled: Optional[bool] = None
    auto_save_min_score: Optional[AutoSaveMinScore] = None
    min_fit_score: Optional[MinFitScore] = None


class JobAlertResponse(CamelModel):
    id: int
    name: str
    keywords: list[str]
    search_mode: SearchMode
    seniority: Seniority
    min_salary: Optional[float] = None
    salary_currency: SalaryCurrency = "any"
    salary_period: SalaryPeriod = "any"
    include_unknown_salary: bool = True
    sources: list[str] = Field(default_factory=list)
    is_active: bool
    frequency_minutes: int
    delivery_mode: AlertDeliveryMode = "instant"
    digest_hour: DigestHour = "08:00"
    auto_save_enabled: bool = False
    auto_save_min_score: Optional[AutoSaveMinScore] = None
    min_fit_score: int = 40
    last_run_at: Optional[datetime] = None
    last_digest_at: Optional[datetime] = None
    last_jobs_found: int = 0
    last_jobs_sent: int = 0
    last_auto_saved: int = 0
    last_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class AlertPreviewResponse(CamelModel):
    estimated_count: int
    sample_jobs: list[JobSearchResult]
    warnings: list[str] = Field(default_factory=list)


class AlertRunNowResponse(CamelModel):
    alert_id: int
    jobs_sent: int
    jobs_found: int
    jobs_after_match_filter: int = 0
    jobs_selected: int = 0
    jobs_failed: int = 0
    message: str
