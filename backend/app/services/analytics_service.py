"""
Analytics service — deterministic aggregations from real user applications.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter

from sqlalchemy.orm import Session

from app.models.application import Application
from app.repositories import application_repository as repo
from app.schemas.analytics import (
    AnalyticsData,
    AnalyticsInsight,
    AnalyticsKpi,
    AnalyticsPeriod,
    ApplicationSource,
    ConversionRates,
    FunnelStage,
    StageDistributionPoint,
    TimeSeriesPoint,
    TopCompanyCount,
    WeeklyDataPoint,
)
from app.schemas.dashboard import StatTrend
from app.services import resume_service
from app.services.resume_parser_service import skills_from_json

STAGE_LABELS = {
    "saved": "Saved",
    "applied": "Applied",
    "interview": "Interview",
    "offer": "Offer",
    "rejected": "Rejected",
}

FUNNEL_STAGES = ("saved", "applied", "interview", "offer")
ALL_STAGES = ("saved", "applied", "interview", "offer", "rejected")


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _ensure_aware(value: dt.datetime) -> dt.datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=dt.timezone.utc)
    return value.astimezone(dt.timezone.utc)


def _period_start(period: AnalyticsPeriod, now: dt.datetime) -> dt.datetime | None:
    if period == "all":
        return None
    days = {"7d": 7, "30d": 30, "90d": 90}[period]
    return now - dt.timedelta(days=days)


def _filter_applications(
    rows: list[Application], period: AnalyticsPeriod, now: dt.datetime
) -> list[Application]:
    start = _period_start(period, now)
    if start is None:
        return rows
    filtered: list[Application] = []
    for row in rows:
        created = _ensure_aware(row.created_at)
        if created >= start:
            filtered.append(row)
    return filtered


def _pct(part: int, whole: int) -> float:
    if whole <= 0:
        return 0.0
    return round((part / whole) * 100, 1)


def _reached_stage(stage: str, threshold: str) -> bool:
    order = list(ALL_STAGES)
    try:
        return order.index(stage) >= order.index(threshold)
    except ValueError:
        return False


def _build_kpis(
    apps: list[Application], conversion: ConversionRates, weekly_avg: float
) -> list[AnalyticsKpi]:
    total = len(apps)
    return [
        AnalyticsKpi(
            id="total-applications",
            label="Total applications",
            value=str(total),
            hint="in selected period",
            icon_key="briefcase",
            tone="indigo",
            trend=StatTrend(value="Live data", direction="flat"),
        ),
        AnalyticsKpi(
            id="interview-rate",
            label="Interview rate",
            value=f"{conversion.interview_rate:g}%",
            hint="reached interview+",
            icon_key="messageSquare",
            tone="sky",
            trend=StatTrend(value="Live data", direction="flat"),
        ),
        AnalyticsKpi(
            id="offer-rate",
            label="Offer rate",
            value=f"{conversion.offer_rate:g}%",
            hint="received offers",
            icon_key="target",
            tone="emerald",
            trend=StatTrend(value="Live data", direction="flat"),
        ),
        AnalyticsKpi(
            id="rejection-rate",
            label="Rejection rate",
            value=f"{conversion.rejection_rate:g}%",
            hint="closed as rejected",
            icon_key="trendingUp",
            tone="rose",
            trend=StatTrend(value="Live data", direction="flat"),
        ),
        AnalyticsKpi(
            id="weekly-average",
            label="Avg / week",
            value=f"{weekly_avg:g}",
            hint="applications added",
            icon_key="clock",
            tone="amber",
            trend=StatTrend(value="Live data", direction="flat"),
        ),
    ]


def _build_conversion_rates(apps: list[Application]) -> ConversionRates:
    total = len(apps)
    if total == 0:
        return ConversionRates(
            interview_rate=0.0,
            offer_rate=0.0,
            rejection_rate=0.0,
            response_rate=0.0,
        )

    interviews = sum(1 for a in apps if a.stage in {"interview", "offer"})
    offers = sum(1 for a in apps if a.stage == "offer")
    rejected = sum(1 for a in apps if a.stage == "rejected")
    applied_plus = sum(1 for a in apps if _reached_stage(a.stage, "applied"))
    progressed = sum(1 for a in apps if a.stage in {"interview", "offer"})

    return ConversionRates(
        interview_rate=_pct(interviews, total),
        offer_rate=_pct(offers, total),
        rejection_rate=_pct(rejected, total),
        response_rate=_pct(progressed, applied_plus) if applied_plus else 0.0,
    )


def _weekly_average(apps: list[Application], period: AnalyticsPeriod, now: dt.datetime) -> float:
    if not apps:
        return 0.0
    if period == "7d":
        weeks = 1.0
    elif period == "30d":
        weeks = 30 / 7
    elif period == "90d":
        weeks = 90 / 7
    else:
        earliest = min(_ensure_aware(a.created_at) for a in apps)
        days = max((now - earliest).days, 1)
        weeks = max(days / 7, 1.0)
    return round(len(apps) / weeks, 1)


def _build_funnel(apps: list[Application]) -> list[FunnelStage]:
    total = len(apps)
    if total == 0:
        return [
            FunnelStage(label=STAGE_LABELS[s], value=0, pct=0.0) for s in FUNNEL_STAGES
        ]

    values: list[int] = []
    for threshold in FUNNEL_STAGES:
        if threshold == "saved":
            count = total
        else:
            count = sum(1 for a in apps if _reached_stage(a.stage, threshold))
        values.append(count)

    return [
        FunnelStage(
            label=STAGE_LABELS[stage],
            value=value,
            pct=_pct(value, total),
        )
        for stage, value in zip(FUNNEL_STAGES, values, strict=True)
    ]


def _build_stage_distribution(apps: list[Application]) -> list[StageDistributionPoint]:
    total = len(apps)
    counts = Counter(a.stage for a in apps)
    return [
        StageDistributionPoint(
            stage=stage,
            label=STAGE_LABELS[stage],
            count=counts.get(stage, 0),
            pct=_pct(counts.get(stage, 0), total),
        )
        for stage in ALL_STAGES
    ]


def _build_applications_over_time(
    apps: list[Application], period: AnalyticsPeriod, now: dt.datetime
) -> list[TimeSeriesPoint]:
    if not apps:
        return []

    if period == "7d":
        buckets: dict[str, int] = {}
        for i in range(6, -1, -1):
            day = (now - dt.timedelta(days=i)).date()
            buckets[day.isoformat()] = 0
        for app in apps:
            day = _ensure_aware(app.created_at).date().isoformat()
            if day in buckets:
                buckets[day] += 1
        return [
            TimeSeriesPoint(
                label=dt.date.fromisoformat(key).strftime("%a"),
                date=key,
                count=count,
            )
            for key, count in buckets.items()
        ]

    # Weekly buckets for 30d / 90d / all
    if period == "30d":
        num_weeks = 5
    elif period == "90d":
        num_weeks = 13
    else:
        earliest = min(_ensure_aware(a.created_at) for a in apps)
        days = max((now - earliest).days, 1)
        num_weeks = min(max(int(days / 7) + 1, 4), 12)

    start = now - dt.timedelta(weeks=num_weeks)
    buckets: dict[int, int] = {i: 0 for i in range(num_weeks)}

    for app in apps:
        created = _ensure_aware(app.created_at)
        if created < start:
            continue
        week_index = int((created - start).days / 7)
        week_index = min(max(week_index, 0), num_weeks - 1)
        buckets[week_index] += 1

    points: list[TimeSeriesPoint] = []
    for i in range(num_weeks):
        week_start = start + dt.timedelta(weeks=i)
        points.append(
            TimeSeriesPoint(
                label=week_start.strftime("%b %d"),
                date=week_start.date().isoformat(),
                count=buckets[i],
            )
        )
    return points


def _build_weekly(apps: list[Application], now: dt.datetime) -> list[WeeklyDataPoint]:
    """Legacy weekly applied/replies series (last 8 weeks)."""
    start = now - dt.timedelta(weeks=8)
    buckets: dict[int, dict[str, int]] = {
        i: {"applied": 0, "replies": 0} for i in range(8)
    }

    for app in apps:
        created = _ensure_aware(app.created_at)
        if created < start:
            continue
        idx = int((created - start).days / 7)
        idx = min(max(idx, 0), 7)
        if _reached_stage(app.stage, "applied"):
            buckets[idx]["applied"] += 1
        if app.stage in {"interview", "offer"}:
            buckets[idx]["replies"] += 1

    points: list[WeeklyDataPoint] = []
    for i in range(8):
        week_start = start + dt.timedelta(weeks=i)
        points.append(
            WeeklyDataPoint(
                label=week_start.strftime("%b %d"),
                applied=buckets[i]["applied"],
                replies=buckets[i]["replies"],
            )
        )
    return points


def _build_top_companies(apps: list[Application]) -> list[TopCompanyCount]:
    counter = Counter(a.company for a in apps)
    return [
        TopCompanyCount(company=company, count=count)
        for company, count in counter.most_common(8)
    ]


def _build_sources(apps: list[Application]) -> list[ApplicationSource]:
    total = len(apps)
    if total == 0:
        return []
    counter = Counter((a.source or "Unknown").strip() for a in apps)
    return [
        ApplicationSource(label=label, pct=_pct(count, total))
        for label, count in counter.most_common(6)
    ]


def _build_ai_insights(
    db: Session, user_id: int, apps: list[Application]
) -> list[AnalyticsInsight]:
    if not apps:
        return [
            AnalyticsInsight(
                id="empty",
                tone="zinc",
                title="Add applications to unlock analytics",
                body="Save jobs or create applications to see conversion trends and AI insights.",
            )
        ]

    insights: list[AnalyticsInsight] = []

    # Skill-based interview rate (from stored match metadata / role text)
    with_docker = [a for a in apps if "docker" in f"{a.role} {a.notes or ''}".lower()]
    without_docker = [a for a in apps if a not in with_docker]
    docker_interview = sum(1 for a in with_docker if a.stage in {"interview", "offer"})
    other_interview = sum(1 for a in without_docker if a.stage in {"interview", "offer"})
    if with_docker and without_docker:
        docker_rate = _pct(docker_interview, len(with_docker))
        other_rate = _pct(other_interview, len(without_docker))
        if docker_rate > other_rate:
            diff = round(docker_rate - other_rate)
            insights.append(
                AnalyticsInsight(
                    id="docker-skills",
                    tone="emerald",
                    title=f"Docker-related roles convert {diff}% higher to interviews",
                    body="Roles mentioning Docker in your pipeline show stronger progression to interview stages.",
                )
            )

    backend_hits = sum(
        1
        for a in apps
        if any(
            term in a.role.lower()
            for term in ("backend", "python", "api", "fastapi", "django")
        )
    )
    frontend_hits = sum(
        1
        for a in apps
        if any(term in a.role.lower() for term in ("frontend", "react", "next.js", "ui"))
    )
    if backend_hits > frontend_hits:
        insights.append(
            AnalyticsInsight(
                id="role-focus",
                tone="sky",
                title="You apply mostly to backend roles",
                body=f"{_pct(backend_hits, len(apps))}% of applications target backend or API engineering titles.",
            )
        )
    elif frontend_hits > backend_hits:
        insights.append(
            AnalyticsInsight(
                id="role-focus",
                tone="sky",
                title="You apply mostly to frontend roles",
                body=f"{_pct(frontend_hits, len(apps))}% of applications target frontend or UI engineering titles.",
            )
        )

    remote_apps = [a for a in apps if "remote" in a.location.lower()]
    onsite_apps = [a for a in apps if a not in remote_apps]
    if remote_apps and onsite_apps:
        remote_progress = sum(1 for a in remote_apps if a.stage in {"interview", "offer"})
        onsite_progress = sum(1 for a in onsite_apps if a.stage in {"interview", "offer"})
        remote_rate = _pct(remote_progress, len(remote_apps))
        onsite_rate = _pct(onsite_progress, len(onsite_apps))
        if remote_rate >= onsite_rate:
            insights.append(
                AnalyticsInsight(
                    id="remote-fit",
                    tone="indigo",
                    title="Your best response rate is on remote jobs",
                    body=f"Remote roles progress at {remote_rate}% vs {onsite_rate}% for other locations.",
                )
            )

    resume = resume_service.get_user_resume(db, user_id)
    if resume:
        skills = skills_from_json(resume.extracted_skills)
        if skills:
            insights.append(
                AnalyticsInsight(
                    id="resume-skills",
                    tone="amber",
                    title=f"Resume highlights {skills[0]} and {len(skills) - 1} more skills",
                    body="Use Jobs search match scores to prioritize roles aligned with your extracted skill set.",
                )
            )

    high_match = [a for a in apps if (a.match_score or 0) >= 80]
    if high_match:
        insights.append(
            AnalyticsInsight(
                id="high-match",
                tone="emerald",
                title=f"{len(high_match)} applications strongly match your resume",
                body="Prioritize follow-ups on high-match saved roles to improve conversion.",
            )
        )

    if not insights:
        insights.append(
            AnalyticsInsight(
                id="keep-going",
                tone="zinc",
                title="Pipeline is building",
                body="Move applications through stages to unlock deeper conversion insights.",
            )
        )

    return insights[:4]


def get_analytics_data(
    db: Session, user_id: int, period: AnalyticsPeriod = "30d"
) -> AnalyticsData:
    now = _utc_now()
    rows = repo.get_user_applications(db, user_id)
    apps = _filter_applications(rows, period, now)

    conversion = _build_conversion_rates(apps)
    weekly_avg = _weekly_average(apps, period, now)

    return AnalyticsData(
        period=period,
        total_applications=len(apps),
        weekly_average=weekly_avg,
        kpis=_build_kpis(apps, conversion, weekly_avg),
        funnel=_build_funnel(apps),
        weekly=_build_weekly(apps, now),
        applications_over_time=_build_applications_over_time(apps, period, now),
        stage_distribution=_build_stage_distribution(apps),
        top_companies=_build_top_companies(apps),
        conversion_rates=conversion,
        ai_insights=_build_ai_insights(db, user_id, apps),
        sources=_build_sources(apps),
    )
