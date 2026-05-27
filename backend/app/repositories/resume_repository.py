"""
Resume repository — database access only.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.resume import Resume


def get_user_resume(db: Session, user_id: int) -> Resume | None:
    return (
        db.query(Resume)
        .filter(Resume.user_id == user_id)
        .order_by(Resume.created_at.desc())
        .first()
    )


def replace_user_resume(
    db: Session,
    *,
    user_id: int,
    filename: str,
    extracted_text: str,
    extracted_skills: str,
    summary: str,
) -> Resume:
    existing = (
        db.query(Resume).filter(Resume.user_id == user_id).all()
    )
    for row in existing:
        db.delete(row)

    row = Resume(
        user_id=user_id,
        filename=filename,
        extracted_text=extracted_text,
        extracted_skills=extracted_skills,
        summary=summary,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row
