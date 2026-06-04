"""
Dashboard schema.

Mirrors `frontend/types/dashboard.ts`. One aggregated payload per
dashboard render: stats, recent applications, activity, and upcoming
interviews. Icons and tones are sent as semantic strings — the frontend
maps them to actual React components.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.application import ApplicationResponse
from app.schemas.base import CamelModel

StatTone = Literal["indigo", "sky", "emerald", "amber", "rose", "zinc"]
StatTrendDirection = Literal["up", "down", "flat"]
StatIconKey = Literal[
    "briefcase",
    "messageSquare",
    "target",
    "trendingUp",
    "clock",
]
ActivityKind = Literal[
    "applied",
    "interview",
    "offer",
    "rejected",
    "reply",
    "saved",
    "note",
]


class StatTrend(CamelModel):
    value: str
    direction: StatTrendDirection


class DashboardStat(CamelModel):
    id: str
    label: str
    value: str
    hint: str
    icon_key: StatIconKey
    tone: StatTone
    trend: StatTrend


class ActivityEvent(CamelModel):
    id: str
    kind: ActivityKind
    company: str
    role: str
    timestamp: str


class Interview(CamelModel):
    id: str
    company: str
    role: str
    type: str
    when: str
    duration_min: int


class AiInsight(CamelModel):
    id: str
    tone: StatTone
    title: str
    body: str


class PipelineCounts(CamelModel):
    ready_to_apply: int = 0
    applied: int = 0
    interview: int = 0
    offers: int = 0


class DashboardData(CamelModel):
    stats: list[DashboardStat]
    recent_applications: list[ApplicationResponse]
    activity: list[ActivityEvent]
    upcoming_interviews: list[Interview]
    ai_insights: list[AiInsight] = Field(default_factory=list)
    high_priority_jobs: list[ApplicationResponse] = Field(default_factory=list)
    jobs_ready_to_apply: list[ApplicationResponse] = Field(default_factory=list)
    auto_saved_jobs: list[ApplicationResponse] = Field(default_factory=list)
    pipeline_counts: PipelineCounts = Field(default_factory=PipelineCounts)
