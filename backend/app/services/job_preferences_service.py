"""Dismiss jobs and hide companies (user-scoped)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.job_preference import DismissedJob, HiddenCompany
from app.schemas.job_preferences import (
    DismissJobRequest,
    DismissJobResponse,
    HiddenCompaniesResponse,
    HiddenCompanyItem,
    HideCompanyRequest,
    HideCompanyResponse,
)
from app.services.job_normalization import normalize_company_name, normalize_job_url


def dismiss_job(
    db: Session,
    user_id: int,
    body: DismissJobRequest,
) -> DismissJobResponse:
    url = body.url.strip()
    url_norm = normalize_job_url(url)
    existing = (
        db.query(DismissedJob)
        .filter(
            DismissedJob.user_id == user_id,
            DismissedJob.job_url_normalized == url_norm,
        )
        .first()
    )
    if existing is None:
        db.add(
            DismissedJob(
                user_id=user_id,
                job_url=url,
                job_url_normalized=url_norm,
                job_title=body.title.strip() if body.title else None,
                company=body.company.strip() if body.company else None,
            )
        )
        db.commit()
        return DismissJobResponse(dismissed=True, already_dismissed=False)

    return DismissJobResponse(dismissed=True, already_dismissed=True)


def hide_company(
    db: Session,
    user_id: int,
    body: HideCompanyRequest,
) -> HideCompanyResponse:
    company = body.company.strip()
    company_norm = normalize_company_name(company)
    if not company_norm:
        return HideCompanyResponse(hidden=False, already_hidden=False)

    existing = (
        db.query(HiddenCompany)
        .filter(
            HiddenCompany.user_id == user_id,
            HiddenCompany.company_normalized == company_norm,
        )
        .first()
    )
    if existing is None:
        db.add(
            HiddenCompany(
                user_id=user_id,
                company=company,
                company_normalized=company_norm,
            )
        )
        db.commit()
        return HideCompanyResponse(hidden=True, already_hidden=False)

    return HideCompanyResponse(hidden=True, already_hidden=True)


def list_hidden_companies(db: Session, user_id: int) -> HiddenCompaniesResponse:
    rows = (
        db.query(HiddenCompany)
        .filter(HiddenCompany.user_id == user_id)
        .order_by(HiddenCompany.company.asc())
        .all()
    )
    return HiddenCompaniesResponse(
        companies=[
            HiddenCompanyItem(
                id=row.id,
                company=row.company,
                created_at=row.created_at.isoformat(),
            )
            for row in rows
        ]
    )


def unhide_company(db: Session, user_id: int, company: str) -> bool:
    company_norm = normalize_company_name(company)
    row = (
        db.query(HiddenCompany)
        .filter(
            HiddenCompany.user_id == user_id,
            HiddenCompany.company_normalized == company_norm,
        )
        .first()
    )
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True
