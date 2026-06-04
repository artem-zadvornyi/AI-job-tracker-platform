"""
Application repository — raw database access only.

No business rules here; services enforce validation and ownership.
"""

from __future__ import annotations


from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.application import Application
from app.schemas.application import ApplicationCreate, ApplicationUpdate
from app.services.job_normalization import normalize_job_url
from app.services.resume_parser_service import skills_to_json


def get_user_applications(db: Session, user_id: int) -> list[Application]:
    return (
        db.query(Application)
        .filter(Application.user_id == user_id)
        .order_by(
            func.coalesce(Application.priority_score, 0).desc(),
            Application.updated_at.desc(),
        )
        .all()
    )


def get_user_application(
    db: Session, user_id: int, application_id: int
) -> Application | None:
    return (
        db.query(Application)
        .filter(Application.id == application_id, Application.user_id == user_id)
        .first()
    )


def create_application(
    db: Session, user_id: int, data: ApplicationCreate
) -> Application:
    row = Application(
        user_id=user_id,
        company=data.company,
        role=data.role,
        location=data.location,
        salary=data.salary,
        source=data.source,
        stage=data.stage,
        application_status=data.application_status,
        status_reason=data.status_reason,
        notes=data.notes,
        match_score=data.match_score,
        matched_skills=skills_to_json(data.matched_skills) if data.matched_skills else None,
        missing_skills=skills_to_json(data.missing_skills) if data.missing_skills else None,
        match_recommendation=data.recommendation,
        strengths=skills_to_json(data.strengths) if data.strengths else None,
        match_explanation=data.match_explanation,
        priority_score=data.priority_score,
        auto_saved=data.auto_saved,
        job_url=data.job_url,
        cover_letter_short=data.cover_letter_short,
        cover_letter_full=data.cover_letter_full,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_application(
    db: Session, row: Application, data: ApplicationUpdate
) -> Application:
    updates = data.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(row, key, value)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def delete_application(db: Session, row: Application) -> None:
    db.delete(row)
    db.commit()


def find_duplicate_application(
    db: Session,
    *,
    user_id: int,
    company: str,
    role: str,
    url: str,
) -> Application | None:
    company_key = company.strip().lower()
    role_key = role.strip().lower()
    url_key = url.strip()

    conditions = [
        (func.lower(Application.company) == company_key)
        & (func.lower(Application.role) == role_key)
    ]
    if url_key:
        conditions.append(Application.notes.contains(url_key))
        url_norm = normalize_job_url(url_key)
        for row in (
            db.query(Application)
            .filter(
                Application.user_id == user_id,
                Application.job_url.isnot(None),
                Application.job_url != "",
            )
            .all()
        ):
            if row.job_url and normalize_job_url(row.job_url) == url_norm:
                return row

    return (
        db.query(Application)
        .filter(Application.user_id == user_id, or_(*conditions))
        .first()
    )
