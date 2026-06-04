"""
Dashboard service — aggregates real user application data for stats.
"""

from __future__ import annotations

from collections import Counter

from sqlalchemy.orm import Session

from app.repositories import application_repository as repo
from app.schemas.dashboard import (
    ActivityEvent,
    ActivityKind,
    AiInsight,
    DashboardData,
    DashboardStat,
    Interview,
    PipelineCounts,
    StatTrend,
)
from app.services import resume_service
from app.services.application_service import prepare_user_application_rows, to_response
from app.services.resume_parser_service import skills_from_json


def get_dashboard_data(db: Session, user_id: int) -> DashboardData:
    rows = prepare_user_application_rows(db, user_id)
    apps = [to_response(row, db=db, user_id=user_id) for row in rows]

    total = len(apps)
    interviews = sum(1 for a in apps if a.stage == "interview")
    offers = sum(1 for a in apps if a.stage == "offer")
    applied_or_beyond = sum(
        1 for a in apps if a.stage in {"applied", "interview", "offer", "rejected"}
    )
    progressed = sum(1 for a in apps if a.stage in {"interview", "offer"})
    response_rate = (
        round((progressed / applied_or_beyond) * 100, 1) if applied_or_beyond else 0.0
    )

    stats: list[DashboardStat] = [
        DashboardStat(
            id="applications",
            label="Applications",
            value=str(total),
            hint="in pipeline",
            icon_key="briefcase",
            tone="indigo",
            trend=StatTrend(value="Live data", direction="flat"),
        ),
        DashboardStat(
            id="interviews",
            label="Interviews",
            value=str(interviews),
            hint="active",
            icon_key="messageSquare",
            tone="sky",
            trend=StatTrend(value="Live data", direction="flat"),
        ),
        DashboardStat(
            id="offers",
            label="Offers",
            value=str(offers),
            hint="received",
            icon_key="target",
            tone="emerald",
            trend=StatTrend(value="Live data", direction="flat"),
        ),
        DashboardStat(
            id="response-rate",
            label="Response rate",
            value=f"{response_rate:g}%",
            hint="interview + offer / applied+",
            icon_key="trendingUp",
            tone="amber",
            trend=StatTrend(value="Live data", direction="flat"),
        ),
    ]

    recent = apps[:5]

    activity: list[ActivityEvent] = []
    for app in apps[:6]:
        kind = _stage_to_activity_kind(app.application_status)
        activity.append(
            ActivityEvent(
                id=f"ev-{app.id}",
                kind=kind,
                company=app.company,
                role=app.role,
                timestamp=app.applied_at,
            )
        )

    upcoming: list[Interview] = []
    for app in apps:
        if app.application_status != "interview":
            continue
        upcoming.append(
            Interview(
                id=f"iv-{app.id}",
                company=app.company,
                role=app.role,
                type="Interview scheduled",
                when=app.applied_at,
                duration_min=60,
            )
        )
        if len(upcoming) >= 3:
            break

    ai_insights = _build_ai_insights(db, user_id, apps)

    high_priority = [
        app
        for app in apps
        if app.application_status in {"saved", "needs_resume_update", "needs_cover_letter", "ready_to_apply"}
        and app.priority_score is not None
        and app.priority_score >= 70
    ][:5]

    ready_to_apply = [
        app for app in apps if app.application_status == "ready_to_apply"
    ][:5]

    auto_saved = [app for app in apps if app.auto_saved][:5]

    pipeline_counts = PipelineCounts(
        ready_to_apply=sum(1 for a in apps if a.application_status == "ready_to_apply"),
        applied=sum(1 for a in apps if a.application_status == "applied"),
        interview=sum(1 for a in apps if a.application_status == "interview"),
        offers=sum(1 for a in apps if a.application_status == "offer"),
    )

    return DashboardData(
        stats=stats,
        recent_applications=recent,
        activity=activity,
        upcoming_interviews=upcoming,
        ai_insights=ai_insights,
        high_priority_jobs=high_priority,
        jobs_ready_to_apply=ready_to_apply,
        auto_saved_jobs=auto_saved,
        pipeline_counts=pipeline_counts,
    )


def _build_ai_insights(db: Session, user_id: int, apps: list) -> list[AiInsight]:
    resume = resume_service.get_user_resume(db, user_id)
    insights: list[AiInsight] = []

    if resume is None:
        insights.append(
            AiInsight(
                id="upload-resume",
                tone="indigo",
                title="Upload your resume to unlock AI matching",
                body="Go to the Resume page and upload a PDF or TXT file to score jobs against your skills.",
            )
        )
        return insights

    scored = [app for app in apps if app.match_score is not None]
    strong = [app for app in scored if app.match_score >= 80]

    if strong:
        preview = ", ".join(f"{app.company}" for app in strong[:3])
        insights.append(
            AiInsight(
                id="strong-matches",
                tone="emerald",
                title=f"{len(strong)} job{'s' if len(strong) != 1 else ''} strongly match your resume",
                body=f"Top matches include {preview}. Prioritize these in your pipeline.",
            )
        )

    missing_counter: Counter[str] = Counter()
    backend_hits = 0
    frontend_hits = 0

    for app in scored:
        missing_counter.update(app.missing_skills)
        role_lower = app.role.lower()
        if any(term in role_lower for term in ("backend", "python", "api", "fastapi", "django")):
            backend_hits += 1
        if any(term in role_lower for term in ("frontend", "react", "next.js", "ui")):
            frontend_hits += 1

    if missing_counter:
        top_missing = missing_counter.most_common(1)[0][0]
        insights.append(
            AiInsight(
                id="missing-skill",
                tone="amber",
                title=f"Most missing skill: {top_missing}",
                body=f"Appears in {missing_counter[top_missing]} saved role{'s' if missing_counter[top_missing] != 1 else ''}. Consider highlighting or learning it.",
            )
        )

    if backend_hits >= frontend_hits and backend_hits > 0:
        insights.append(
            AiInsight(
                id="role-fit",
                tone="sky",
                title="Backend roles match you best",
                body="Your saved applications skew toward backend and API-focused engineering roles.",
            )
        )
    elif frontend_hits > backend_hits:
        insights.append(
            AiInsight(
                id="role-fit",
                tone="sky",
                title="Frontend roles match you best",
                body="Your pipeline aligns strongly with frontend and UI engineering opportunities.",
            )
        )

    if not insights:
        insights.append(
            AiInsight(
                id="keep-searching",
                tone="zinc",
                title="Search jobs to discover AI-ranked matches",
                body="Use the Jobs page to find remote roles scored against your uploaded resume.",
            )
        )

    return insights[:3]


def _stage_to_activity_kind(stage: str) -> ActivityKind:
    mapping: dict[str, ActivityKind] = {
        "saved": "saved",
        "needs_resume_update": "saved",
        "needs_cover_letter": "saved",
        "ready_to_apply": "saved",
        "applied": "applied",
        "interview": "interview",
        "offer": "offer",
        "rejected": "rejected",
    }
    return mapping.get(stage, "note")
