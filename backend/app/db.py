"""
Database configuration (SQLAlchemy).

We use SQLite locally for a zero-dependency dev experience. In the next
milestone this will be swapped to PostgreSQL by changing DATABASE_URL.

Auth requires persistent storage for:
- duplicate email checks
- password hashes
- user identity across requests
"""

from __future__ import annotations

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    pass


def _normalize_database_url(url: str) -> str:
    """
    Accepts common Postgres URL variants and returns a SQLAlchemy-compatible DSN.

    - `postgres://...` is normalized to `postgresql+psycopg://...`
    - `postgresql://...` is normalized to `postgresql+psycopg://...`
    - SQLite URLs are passed through unchanged.
    """
    if url.startswith("sqlite"):
        return url
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url


connect_args: dict[str, object] = {}
database_url = _normalize_database_url(os.getenv("DATABASE_URL", settings.DATABASE_URL))

if database_url.startswith("sqlite"):
    # SQLite needs this for multithreaded dev server.
    connect_args = {"check_same_thread": False}

engine = create_engine(
    database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db() -> None:
    # Import models so SQLAlchemy sees them before create_all.
    from app.models import application as _application  # noqa: F401
    from app.models import resume as _resume  # noqa: F401
    from app.models import user as _user  # noqa: F401

    Base.metadata.create_all(bind=engine)

