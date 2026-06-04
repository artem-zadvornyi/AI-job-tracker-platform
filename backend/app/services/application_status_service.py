"""Normalize and backfill application pipeline status fields."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.application import Application
from app.schemas.application import VALID_APPLICATION_STATUSES
from app.services.application_readiness_service import (
    can_evaluate_readiness,
    evaluate_application_readiness,
    format_status_label,
)

STAGE_TO_APPLICATION_STATUS: dict[str, str] = {
    "saved": "saved",
    "applied": "applied",
    "interview": "interview",
    "offer": "offer",
    "rejected": "rejected",
}

DEFAULT_REASON_BY_STATUS: dict[str, str] = {
    "saved": "Saved to your pipeline",
    "applied": "Marked as applied",
    "interview": "Interview scheduled",
    "offer": "Offer received",
    "rejected": "Marked as rejected",
}


def infer_application_status_from_stage(stage: str | None) -> str:
    if not stage:
        return "saved"
    normalized = stage.strip().lower()
    if normalized in STAGE_TO_APPLICATION_STATUS:
        return STAGE_TO_APPLICATION_STATUS[normalized]
    if normalized in VALID_APPLICATION_STATUSES:
        return normalized
    return "saved"


def resolve_application_status(row: Application) -> str:
    raw = getattr(row, "application_status", None)
    if raw and str(raw).strip() in VALID_APPLICATION_STATUSES:
        return str(raw).strip()
    return infer_application_status_from_stage(row.stage)


def _coarse_stage(application_status: str) -> str:
    if application_status in STAGE_TO_APPLICATION_STATUS:
        return application_status
    return "saved"


def ensure_application_pipeline_status(
    db: Session,
    row: Application,
    *,
    evaluate_readiness: bool = True,
) -> bool:
    """
    Ensure row has valid application_status and status_reason.
    Optionally evaluate readiness for pre-apply statuses.
    Returns True when the row was modified.
    """
    changed = False
    status = resolve_application_status(row)

    if row.application_status != status:
        row.application_status = status
        changed = True

    if row.stage != _coarse_stage(status):
        row.stage = _coarse_stage(status)
        changed = True

    if not row.status_reason:
        row.status_reason = DEFAULT_REASON_BY_STATUS.get(
            status,
            format_status_label(status),
        )
        changed = True

    if evaluate_readiness and can_evaluate_readiness(status):
        before_status = row.application_status
        before_reason = row.status_reason
        result = evaluate_application_readiness(row)
        if before_status != result.status or before_reason != result.reason:
            row.application_status = result.status
            row.status_reason = result.reason
            row.stage = _coarse_stage(result.status)
            changed = True

    if changed:
        db.add(row)

    return changed


def backfill_all_applications(db: Session, *, evaluate_readiness: bool = True) -> int:
    """Backfill pipeline fields for every application row. Returns rows updated."""
    rows = db.query(Application).all()
    updated = 0
    for row in rows:
        if ensure_application_pipeline_status(db, row, evaluate_readiness=evaluate_readiness):
            updated += 1
    if updated:
        db.commit()
    return updated
