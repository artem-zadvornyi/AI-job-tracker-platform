"""Authentication endpoints: register, login, me."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies.auth import get_current_user
from app.dependencies.db import get_db
from app.schemas.auth import LoginRequest, MeResponse, RegisterRequest, TokenResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=TokenResponse,
    response_model_by_alias=True,
    summary="Register a new user and return an access token",
)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    token = auth_service.register_user(
        db=db, email=payload.email, password=payload.password, full_name=payload.full_name
    )
    return TokenResponse(access_token=token)


@router.post(
    "/login",
    response_model=TokenResponse,
    response_model_by_alias=True,
    summary="Login with email/password and return an access token",
)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    token = auth_service.login_user(db=db, email=payload.email, password=payload.password)
    return TokenResponse(access_token=token)


@router.get(
    "/me",
    response_model=MeResponse,
    response_model_by_alias=True,
    summary="Get current authenticated user",
)
def me(user=Depends(get_current_user)) -> MeResponse:
    return MeResponse(id=user.id, email=user.email, full_name=user.full_name)

