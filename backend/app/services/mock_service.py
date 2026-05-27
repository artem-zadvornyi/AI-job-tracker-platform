"""
Mock service layer.

Returns hard-coded data that mirrors `frontend/data/mock/*.ts` byte-for-byte
so the disconnected mock experience matches what the backend serves. Once
PostgreSQL + SQLAlchemy are wired in, these functions are replaced by
real repository calls — every route already imports through this module,
so the swap is local to this file.
"""

from __future__ import annotations

from app.schemas.analytics import (
    AnalyticsData,
    AnalyticsKpi,
    ApplicationSource,
    FunnelStage,
    TopCompany,
    WeeklyDataPoint,
)
from app.schemas.application import ApplicationResponse
from app.schemas.dashboard import (
    ActivityEvent,
    DashboardData,
    DashboardStat,
    Interview,
    StatTrend,
)
from app.schemas.user import UserProfile


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------

_APPLICATIONS: list[ApplicationResponse] = [
    ApplicationResponse(
        id="app-1",
        company="Linear",
        role="Senior Frontend Engineer",
        location="Remote · US/EU",
        salary="$160k – $200k",
        applied_at="Saved 1d ago",
        stage="saved",
        source="LinkedIn",
    ),
    ApplicationResponse(
        id="app-2",
        company="Vercel",
        role="Platform Engineer",
        location="Remote · Worldwide",
        salary="$170k – $210k",
        applied_at="Saved 2d ago",
        stage="saved",
        source="Referral",
    ),
    ApplicationResponse(
        id="app-3",
        company="Stripe",
        role="Fullstack Engineer",
        location="Remote · NA",
        salary="$180k – $230k",
        applied_at="Applied 5d ago",
        stage="applied",
        source="Company site",
    ),
    ApplicationResponse(
        id="app-4",
        company="Notion",
        role="Product Engineer",
        location="San Francisco · Hybrid",
        salary="$175k – $220k",
        applied_at="Applied 1w ago",
        stage="applied",
        source="LinkedIn",
    ),
    ApplicationResponse(
        id="app-5",
        company="Cloudflare",
        role="Edge Platform Engineer",
        location="Remote · US",
        salary="$165k – $205k",
        applied_at="Applied 9d ago",
        stage="applied",
        source="AngelList",
    ),
    ApplicationResponse(
        id="app-6",
        company="Figma",
        role="Senior Software Engineer",
        location="New York · Hybrid",
        salary="$190k – $240k",
        applied_at="Interview · Thu 2:00 PM",
        stage="interview",
        source="Recruiter",
    ),
    ApplicationResponse(
        id="app-7",
        company="Datadog",
        role="Backend Engineer",
        location="Remote · US",
        salary="$170k – $215k",
        applied_at="Interview · Fri 11:00 AM",
        stage="interview",
        source="LinkedIn",
    ),
    ApplicationResponse(
        id="app-8",
        company="Anthropic",
        role="Backend Engineer",
        location="Remote · NA",
        salary="$210k – $260k",
        applied_at="Offer · respond by Fri",
        stage="offer",
        source="Referral",
    ),
    ApplicationResponse(
        id="app-9",
        company="Ramp",
        role="Staff Frontend Engineer",
        location="NYC · Hybrid",
        salary="$220k – $270k",
        applied_at="Offer received",
        stage="offer",
        source="Recruiter",
    ),
    ApplicationResponse(
        id="app-10",
        company="Airbnb",
        role="Senior Software Engineer",
        location="Remote · US",
        applied_at="Rejected 3d ago",
        stage="rejected",
        source="LinkedIn",
    ),
    ApplicationResponse(
        id="app-11",
        company="Shopify",
        role="Senior Backend Engineer",
        location="Remote · NA",
        applied_at="Rejected 1w ago",
        stage="rejected",
        source="Company site",
    ),
]


def get_applications() -> list[ApplicationResponse]:
    return list(_APPLICATIONS)


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

_DASHBOARD_STATS: list[DashboardStat] = [
    DashboardStat(
        id="applications",
        label="Applications",
        value="24",
        hint="this month",
        icon_key="briefcase",
        tone="indigo",
        trend=StatTrend(value="+6 vs last month", direction="up"),
    ),
    DashboardStat(
        id="interviews",
        label="Interviews",
        value="5",
        hint="scheduled",
        icon_key="messageSquare",
        tone="sky",
        trend=StatTrend(value="+2 this week", direction="up"),
    ),
    DashboardStat(
        id="offers",
        label="Offers",
        value="2",
        hint="in negotiation",
        icon_key="target",
        tone="emerald",
        trend=StatTrend(value="+1 vs last month", direction="up"),
    ),
    DashboardStat(
        id="response-rate",
        label="Response rate",
        value="32%",
        hint="last 30 days",
        icon_key="trendingUp",
        tone="amber",
        trend=StatTrend(value="+4.1% vs avg", direction="up"),
    ),
]

_ACTIVITY: list[ActivityEvent] = [
    ActivityEvent(
        id="ev-1",
        kind="offer",
        company="Anthropic",
        role="Backend Engineer",
        timestamp="2h ago",
    ),
    ActivityEvent(
        id="ev-2",
        kind="interview",
        company="Figma",
        role="Senior Software Engineer",
        timestamp="5h ago",
    ),
    ActivityEvent(
        id="ev-3",
        kind="reply",
        company="Stripe",
        role="Fullstack Engineer",
        timestamp="Yesterday",
    ),
    ActivityEvent(
        id="ev-4",
        kind="applied",
        company="Cloudflare",
        role="Edge Platform Engineer",
        timestamp="2d ago",
    ),
    ActivityEvent(
        id="ev-5",
        kind="rejected",
        company="Airbnb",
        role="Senior Software Engineer",
        timestamp="3d ago",
    ),
    ActivityEvent(
        id="ev-6",
        kind="saved",
        company="Linear",
        role="Senior Frontend Engineer",
        timestamp="3d ago",
    ),
]

_UPCOMING_INTERVIEWS: list[Interview] = [
    Interview(
        id="iv-1",
        company="Figma",
        role="Senior Software Engineer",
        type="System Design · Onsite",
        when="Thu, May 28 · 2:00 PM",
        duration_min=60,
    ),
    Interview(
        id="iv-2",
        company="Datadog",
        role="Backend Engineer",
        type="Technical Screen",
        when="Fri, May 29 · 11:00 AM",
        duration_min=45,
    ),
    Interview(
        id="iv-3",
        company="Anthropic",
        role="Backend Engineer",
        type="Final Round",
        when="Mon, Jun 1 · 10:00 AM",
        duration_min=90,
    ),
]


def get_dashboard_data() -> DashboardData:
    return DashboardData(
        stats=list(_DASHBOARD_STATS),
        recent_applications=_APPLICATIONS[:5],
        activity=list(_ACTIVITY),
        upcoming_interviews=list(_UPCOMING_INTERVIEWS),
    )


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------

_ANALYTICS_KPIS: list[AnalyticsKpi] = [
    AnalyticsKpi(
        id="response-rate",
        label="Response rate",
        value="32%",
        hint="last 30 days",
        icon_key="trendingUp",
        tone="emerald",
        trend=StatTrend(value="+4.1% vs avg", direction="up"),
    ),
    AnalyticsKpi(
        id="interview-conversion",
        label="Interview conversion",
        value="22.5%",
        hint="reply → interview",
        icon_key="messageSquare",
        tone="indigo",
        trend=StatTrend(value="+2.3% vs last cycle", direction="up"),
    ),
    AnalyticsKpi(
        id="offer-rate",
        label="Offer rate",
        value="3.75%",
        hint="application → offer",
        icon_key="target",
        tone="amber",
        trend=StatTrend(value="+0.4% vs last cycle", direction="up"),
    ),
    AnalyticsKpi(
        id="avg-reply",
        label="Avg time to reply",
        value="4.2d",
        hint="median",
        icon_key="clock",
        tone="sky",
        trend=StatTrend(value="-1.1d faster", direction="down"),
    ),
]

_WEEKLY: list[WeeklyDataPoint] = [
    WeeklyDataPoint(label="W1", applied=6, replies=1),
    WeeklyDataPoint(label="W2", applied=9, replies=3),
    WeeklyDataPoint(label="W3", applied=4, replies=2),
    WeeklyDataPoint(label="W4", applied=12, replies=5),
    WeeklyDataPoint(label="W5", applied=8, replies=4),
    WeeklyDataPoint(label="W6", applied=14, replies=6),
    WeeklyDataPoint(label="W7", applied=11, replies=5),
    WeeklyDataPoint(label="W8", applied=16, replies=8),
]

_FUNNEL: list[FunnelStage] = [
    FunnelStage(label="Applied", value=80, pct=100),
    FunnelStage(label="Recruiter reply", value=32, pct=40),
    FunnelStage(label="Phone screen", value=18, pct=22.5),
    FunnelStage(label="Onsite", value=8, pct=10),
    FunnelStage(label="Offer", value=3, pct=3.75),
]

_TOP_COMPANIES: list[TopCompany] = [
    TopCompany(company="Stripe", applied=3, interviews=2, status="active"),
    TopCompany(company="Vercel", applied=2, interviews=1, status="active"),
    TopCompany(company="Anthropic", applied=1, interviews=3, status="offer"),
    TopCompany(company="Figma", applied=2, interviews=2, status="active"),
    TopCompany(company="Airbnb", applied=4, interviews=0, status="rejected"),
]

_SOURCES: list[ApplicationSource] = [
    ApplicationSource(label="LinkedIn", pct=42),
    ApplicationSource(label="Referrals", pct=24),
    ApplicationSource(label="Company sites", pct=18),
    ApplicationSource(label="Recruiters", pct=11),
    ApplicationSource(label="Other", pct=5),
]


def get_analytics_data() -> AnalyticsData:
    return AnalyticsData(
        kpis=list(_ANALYTICS_KPIS),
        weekly=list(_WEEKLY),
        funnel=list(_FUNNEL),
        top_companies=list(_TOP_COMPANIES),
        sources=list(_SOURCES),
    )


# ---------------------------------------------------------------------------
# User profile
# ---------------------------------------------------------------------------

_USER_PROFILE = UserProfile(
    id="user-1",
    name="Alex Thompson",
    email="alex@example.com",
    initials="AT",
    location="Berlin, DE",
    title="Senior Software Engineer",
    experience_years=7,
    resume_file_name="alex-thompson-resume.pdf",
    preferred_role="Remote · Fullstack",
    plan="pro",
)


def get_user_profile() -> UserProfile:
    return _USER_PROFILE
