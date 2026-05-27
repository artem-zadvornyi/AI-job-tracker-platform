"""
Analytics API schemas — mirrors frontend/types/analytics.ts.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.base import CamelModel
from app.schemas.dashboard import StatIconKey, StatTone, StatTrend

AnalyticsPeriod = Literal["7d", "30d", "90d", "all"]
CompanyStatus = Literal["active", "rejected", "offer"]


class AnalyticsKpi(CamelModel):
    id: str
    label: str
    value: str
    hint: str
    icon_key: StatIconKey
    tone: StatTone
    trend: StatTrend


class WeeklyDataPoint(CamelModel):
    label: str
    applied: int
    replies: int


class FunnelStage(CamelModel):
    label: str
    value: int
    pct: float


class TimeSeriesPoint(CamelModel):
    label: str
    date: str
    count: int


class StageDistributionPoint(CamelModel):
    stage: str
    label: str
    count: int
    pct: float


class TopCompanyCount(CamelModel):
    company: str
    count: int


class TopCompany(CamelModel):
    company: str
    applied: int
    interviews: int
    status: CompanyStatus


class ApplicationSource(CamelModel):
    label: str
    pct: float


class ConversionRates(CamelModel):
    interview_rate: float
    offer_rate: float
    rejection_rate: float
    response_rate: float


class AnalyticsInsight(CamelModel):
    id: str
    tone: StatTone
    title: str
    body: str


class AnalyticsData(CamelModel):
    period: AnalyticsPeriod
    total_applications: int
    weekly_average: float
    kpis: list[AnalyticsKpi]
    funnel: list[FunnelStage]
    weekly: list[WeeklyDataPoint]
    applications_over_time: list[TimeSeriesPoint]
    stage_distribution: list[StageDistributionPoint]
    top_companies: list[TopCompanyCount]
    conversion_rates: ConversionRates
    ai_insights: list[AnalyticsInsight] = Field(default_factory=list)
    sources: list[ApplicationSource] = Field(default_factory=list)
