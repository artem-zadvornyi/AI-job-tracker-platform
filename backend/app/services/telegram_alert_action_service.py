"""Telegram inline Save / Dismiss actions for alert jobs."""

from __future__ import annotations

import json
import logging

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.telegram_alert_action import TelegramAlertAction
from app.repositories import application_repository as app_repo
from app.schemas.job import JobSaveRequest, JobSearchResult
from app.schemas.job_preferences import DismissJobRequest
from app.services import job_preferences_service
from app.services.application_readiness_service import format_status_label
from app.services.job_save_service import save_job_as_application

logger = logging.getLogger(__name__)


def _job_from_payload(raw: str) -> JobSearchResult:
    data = json.loads(raw)
    return JobSearchResult.model_validate(data)


def _serialize_job(job: JobSearchResult) -> str:
    return json.dumps(job.model_dump(mode="json"))


def create_pending_actions(
    db: Session,
    *,
    user_id: int,
    alert_id: int,
    jobs: list[JobSearchResult],
) -> dict[str, int]:
    """Return mapping of job URL → TelegramAlertAction id."""
    mapping: dict[str, int] = {}
    for job in jobs:
        row = TelegramAlertAction(
            user_id=user_id,
            alert_id=alert_id,
            job_payload=_serialize_job(job),
            job_url=job.url.strip(),
            status="pending",
        )
        db.add(row)
        db.flush()
        mapping[job.url.strip()] = row.id
    db.commit()
    return mapping


def get_action(db: Session, action_id: int) -> TelegramAlertAction | None:
    return db.query(TelegramAlertAction).filter(TelegramAlertAction.id == action_id).first()


def handle_save_action(db: Session, *, action_id: int, chat_id: str) -> str:
    action = get_action(db, action_id)
    if action is None:
        return "This job action expired. Open the app to save manually."

    connection_chat = _chat_for_user(db, action.user_id)
    if connection_chat != chat_id:
        return "This action is not linked to your account."

    if action.status == "saved":
        return "Already saved to your Applications."

    if action.status == "dismissed":
        return "This job was dismissed."

    try:
        job = _job_from_payload(action.job_payload)
    except (json.JSONDecodeError, ValueError):
        logger.exception("Invalid job payload for action_id=%s", action_id)
        return "Could not load job details. Try saving from the web app."

    body = JobSaveRequest(
        title=job.title,
        company=job.company,
        location=job.location,
        salary=job.salary,
        source=job.source,
        url=job.url,
        description=job.description,
        match_score=job.match_score,
        matched_skills=job.matched_skills or [],
        missing_skills=job.missing_skills or [],
        recommendation=job.recommendation,
    )

    existing = app_repo.find_duplicate_application(
        db,
        user_id=action.user_id,
        company=job.company,
        role=job.title,
        url=job.url,
    )
    if existing is not None:
        action.status = "saved"
        db.commit()
        return f"Already in Applications: {job.title} at {job.company}"

    try:
        saved = save_job_as_application(db, action.user_id, body, auto_saved=False)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_409_CONFLICT:
            action.status = "saved"
            db.commit()
            return f"Already in Applications: {job.title} at {job.company}"
        raise

    action.status = "saved"
    db.commit()

    status_label = format_status_label(saved.application_status)
    return (
        f"Saved.\n\n"
        f"Status:\n{status_label}"
    )


def handle_dismiss_action(db: Session, *, action_id: int, chat_id: str) -> str:
    action = get_action(db, action_id)
    if action is None:
        return "This job action expired."

    connection_chat = _chat_for_user(db, action.user_id)
    if connection_chat != chat_id:
        return "This action is not linked to your account."

    if action.status == "saved":
        return "This job is already saved to Applications."

    title: str | None = None
    company: str | None = None
    try:
        job = _job_from_payload(action.job_payload)
        title = job.title
        company = job.company
    except (json.JSONDecodeError, ValueError):
        pass

    job_preferences_service.dismiss_job(
        db,
        action.user_id,
        DismissJobRequest(url=action.job_url, title=title, company=company),
    )
    action.status = "dismissed"
    db.commit()
    return "Dismissed. This job will not appear in search or future alerts."


def _chat_for_user(db: Session, user_id: int) -> str | None:
    from app.services import telegram_service

    connection = telegram_service.get_verified_connection(db, user_id)
    if connection is None:
        return None
    return connection.telegram_chat_id
