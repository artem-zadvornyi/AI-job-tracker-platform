"""
Authentication service.

Implements:
- register: validate + hash password + prevent duplicates
- login: verify password
"""

from __future__ import annotations

from fastapi import HTTPException, status
from pydantic import EmailStr
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User


def register_user(*, db: Session, email: EmailStr, password: str, full_name: str) -> str:
    existing = db.query(User).filter(User.email == str(email)).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    user = User(
        email=str(email),
        hashed_password=hash_password(password),
        full_name=full_name,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return create_access_token(subject=user.email)


def login_user(*, db: Session, email: EmailStr, password: str) -> str:
    user = db.query(User).filter(User.email == str(email)).first()
    if user is None or not verify_password(password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return create_access_token(subject=user.email)

