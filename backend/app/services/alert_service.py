"""Job alert CRUD and execution."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.alert import JobAlert
from app.schemas.alert import JobAlertCreate, JobAlertResponse, JobAlertUpdate
from app.services.alert_match_filter import (
    ALLOWED_MIN_FIT_SCORES,
    resolve_default_min_fit_score,
)


def _encode_list(values: list[str]) -> str:
    return json.dumps(values)


def _decode_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed if str(item).strip()]


def _to_response(alert: JobAlert) -> JobAlertResponse:
    return JobAlertResponse(
        id=alert.id,
        name=alert.name,
        keywords=_decode_list(alert.keywords),
        search_mode=alert.search_mode,  # type: ignore[arg-type]
        seniority=alert.seniority,  # type: ignore[arg-type]
        min_salary=alert.min_salary,
        salary_currency=alert.salary_currency,  # type: ignore[arg-type]
        salary_period=alert.salary_period,  # type: ignore[arg-type]
        include_unknown_salary=alert.include_unknown_salary,
        sources=_decode_list(alert.sources),
        is_active=alert.is_active,
        frequency_minutes=alert.frequency_minutes,
        delivery_mode=getattr(alert, "delivery_mode", "instant") or "instant",  # type: ignore[arg-type]
        digest_hour=getattr(alert, "digest_hour", "08:00") or "08:00",  # type: ignore[arg-type]
        auto_save_enabled=getattr(alert, "auto_save_enabled", False),
        auto_save_min_score=getattr(alert, "auto_save_min_score", None),
        min_fit_score=getattr(alert, "min_fit_score", 40) or 40,
        last_run_at=alert.last_run_at,
        last_digest_at=getattr(alert, "last_digest_at", None),
        last_jobs_found=getattr(alert, "last_jobs_found", 0) or 0,
        last_jobs_sent=getattr(alert, "last_jobs_sent", 0) or 0,
        last_auto_saved=getattr(alert, "last_auto_saved", 0) or 0,
        last_error=getattr(alert, "last_error", None),
        created_at=alert.created_at,
        updated_at=alert.updated_at,
    )


def list_alerts(db: Session, user_id: int) -> list[JobAlertResponse]:
    rows = (
        db.query(JobAlert)
        .filter(JobAlert.user_id == user_id)
        .order_by(JobAlert.created_at.desc())
        .all()
    )
    return [_to_response(row) for row in rows]


def get_alert(db: Session, user_id: int, alert_id: int) -> JobAlert:
    row = (
        db.query(JobAlert)
        .filter(JobAlert.id == alert_id, JobAlert.user_id == user_id)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    return row


def _resolve_min_fit_score(payload: JobAlertCreate) -> int:
    if payload.min_fit_score is not None:
        return payload.min_fit_score
    return resolve_default_min_fit_score(auto_save_enabled=payload.auto_save_enabled)


def create_alert(db: Session, user_id: int, payload: JobAlertCreate) -> JobAlertResponse:
    keywords = [kw.strip() for kw in payload.keywords if kw.strip()]
    if not keywords:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one keyword is required")

    min_fit_score = _resolve_min_fit_score(payload)
    if min_fit_score not in ALLOWED_MIN_FIT_SCORES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid minimum match score",
        )

    row = JobAlert(
        user_id=user_id,
        name=payload.name.strip(),
        keywords=_encode_list(keywords),
        search_mode=payload.search_mode,
        seniority=payload.seniority,
        min_salary=payload.min_salary,
        salary_currency=payload.salary_currency,
        salary_period=payload.salary_period,
        include_unknown_salary=payload.include_unknown_salary,
        sources=_encode_list(payload.sources),
        is_active=payload.is_active,
        frequency_minutes=payload.frequency_minutes,
        delivery_mode=payload.delivery_mode,
        digest_hour=payload.digest_hour,
        auto_save_enabled=payload.auto_save_enabled,
        auto_save_min_score=payload.auto_save_min_score,
        min_fit_score=min_fit_score,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _to_response(row)


def update_alert(
    db: Session,
    user_id: int,
    alert_id: int,
    payload: JobAlertUpdate,
) -> JobAlertResponse:
    row = get_alert(db, user_id, alert_id)
    data = payload.model_dump(exclude_unset=True)

    if "keywords" in data and data["keywords"] is not None:
        keywords = [kw.strip() for kw in data["keywords"] if kw.strip()]
        if not keywords:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one keyword is required")
        row.keywords = _encode_list(keywords)
        data.pop("keywords")

    if "sources" in data and data["sources"] is not None:
        row.sources = _encode_list(data["sources"])
        data.pop("sources")

    if "min_fit_score" in data and data["min_fit_score"] is not None:
        if data["min_fit_score"] not in ALLOWED_MIN_FIT_SCORES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid minimum match score",
            )

    for key, value in data.items():
        setattr(row, key, value)

    db.commit()
    db.refresh(row)
    return _to_response(row)


def delete_alert(db: Session, user_id: int, alert_id: int) -> None:
    row = get_alert(db, user_id, alert_id)
    db.delete(row)
    db.commit()


def alert_keywords(alert: JobAlert) -> list[str]:
    return _decode_list(alert.keywords)


def alert_sources(alert: JobAlert) -> list[str]:
    return _decode_list(alert.sources)


def mark_alert_run(
    db: Session,
    alert: JobAlert,
    *,
    digest: bool = False,
    jobs_found: int | None = None,
    jobs_sent: int | None = None,
    auto_saved: int | None = None,
    error: str | None = None,
) -> None:
    now = datetime.now(timezone.utc)
    alert.last_run_at = now
    if digest:
        alert.last_digest_at = now
    if jobs_found is not None:
        alert.last_jobs_found = jobs_found
    if jobs_sent is not None:
        alert.last_jobs_sent = jobs_sent
    if auto_saved is not None:
        alert.last_auto_saved = auto_saved
    alert.last_error = error
    db.commit()
