"""Evaluate whether a saved application is ready to apply."""

from __future__ import annotations

from dataclasses import dataclass

from app.models.application import Application
from app.services.resume_parser_service import skills_from_json

ApplicationStatus = str

READINESS_STATUSES = frozenset(
    {
        "saved",
        "needs_resume_update",
        "needs_cover_letter",
        "ready_to_apply",
    }
)

TERMINAL_PIPELINE_STATUSES = frozenset(
    {"applied", "interview", "offer", "rejected"}
)

STATUS_LABELS: dict[str, str] = {
    "saved": "Saved",
    "needs_resume_update": "Needs Resume Update",
    "needs_cover_letter": "Needs Cover Letter",
    "ready_to_apply": "Ready To Apply",
    "applied": "Applied",
    "interview": "Interview",
    "offer": "Offer",
    "rejected": "Rejected",
}


@dataclass(frozen=True)
class ReadinessResult:
    status: ApplicationStatus
    reason: str


def _has_cover_letter(application: Application) -> bool:
    short = (application.cover_letter_short or "").strip()
    full = (application.cover_letter_full or "").strip()
    return bool(short or full)


def evaluate_application_readiness(application: Application) -> ReadinessResult:
    """
    Determine pipeline readiness from missing skills and cover letter state.

    Rules:
    - missing_skills > 3 → needs_resume_update
    - else no cover letter → needs_cover_letter
    - else → ready_to_apply
    """
    missing = skills_from_json(application.missing_skills)
    missing_count = len(missing)

    if missing_count > 3:
        return ReadinessResult(
            status="needs_resume_update",
            reason=f"Missing {missing_count} required skills",
        )

    if not _has_cover_letter(application):
        return ReadinessResult(
            status="needs_cover_letter",
            reason="No cover letter generated",
        )

    return ReadinessResult(
        status="ready_to_apply",
        reason="Ready to apply",
    )


def format_status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status.replace("_", " ").title())


def can_evaluate_readiness(status: str) -> bool:
    return status not in TERMINAL_PIPELINE_STATUSES
