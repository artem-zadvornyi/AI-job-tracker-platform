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


def is_postgres_engine() -> bool:
    """True when the active engine uses PostgreSQL."""
    return engine.dialect.name in {"postgresql", "postgres"}


def boolean_default_sql(value: bool) -> str:
    """
    SQL literal for a BOOLEAN column DEFAULT clause.

    PostgreSQL rejects integer defaults (DEFAULT 0) on boolean columns.
    SQLite accepts 0/1.
    """
    if is_postgres_engine():
        return "true" if value else "false"
    return "1" if value else "0"


def add_boolean_column_sql(
    table: str,
    column: str,
    *,
    default: bool = False,
    not_null: bool = True,
) -> str:
    """Build ALTER TABLE … ADD COLUMN for a boolean field with a safe default."""
    null_clause = " NOT NULL" if not_null else ""
    return (
        f"ALTER TABLE {table} ADD COLUMN {column} BOOLEAN{null_clause} "
        f"DEFAULT {boolean_default_sql(default)}"
    )


def init_db() -> None:
    # Import models so SQLAlchemy sees them before create_all.
    from app.models import alert as _alert  # noqa: F401
    from app.models import application as _application  # noqa: F401
    from app.models import resume as _resume  # noqa: F401
    from app.models import telegram as _telegram  # noqa: F401
    from app.models import telegram_alert_action as _telegram_alert_action  # noqa: F401
    from app.models import job_preference as _job_preference  # noqa: F401
    from app.models import user as _user  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _ensure_alert_schema_columns()
    _ensure_application_schema_columns()
    _ensure_smart_assistant_schema_columns()


def _ensure_smart_assistant_schema_columns() -> None:
    """Add Smart Application Assistant columns on existing databases."""
    from sqlalchemy import inspect, text

    inspector = inspect(engine)

    if "job_alerts" in inspector.get_table_names():
        existing = {column["name"] for column in inspector.get_columns("job_alerts")}
        if "auto_save_enabled" not in existing:
            with engine.begin() as connection:
                connection.execute(
                    text(add_boolean_column_sql("job_alerts", "auto_save_enabled", default=False))
                )
        if "auto_save_min_score" not in existing:
            with engine.begin() as connection:
                connection.execute(
                    text("ALTER TABLE job_alerts ADD COLUMN auto_save_min_score INTEGER")
                )
        if "min_fit_score" not in existing:
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "ALTER TABLE job_alerts ADD COLUMN min_fit_score INTEGER NOT NULL DEFAULT 40"
                    )
                )
        for column, ddl in (
            ("last_jobs_found", "ALTER TABLE job_alerts ADD COLUMN last_jobs_found INTEGER NOT NULL DEFAULT 0"),
            ("last_jobs_sent", "ALTER TABLE job_alerts ADD COLUMN last_jobs_sent INTEGER NOT NULL DEFAULT 0"),
            ("last_auto_saved", "ALTER TABLE job_alerts ADD COLUMN last_auto_saved INTEGER NOT NULL DEFAULT 0"),
            ("last_error", "ALTER TABLE job_alerts ADD COLUMN last_error VARCHAR(500)"),
        ):
            if column not in existing:
                with engine.begin() as connection:
                    connection.execute(text(ddl))


def _ensure_application_schema_columns() -> None:
    """Add application tailoring and priority columns on existing databases."""
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    if "applications" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("applications")}
    migrations: list[tuple[str, str]] = [
        ("strengths", "ALTER TABLE applications ADD COLUMN strengths TEXT"),
        ("match_explanation", "ALTER TABLE applications ADD COLUMN match_explanation TEXT"),
        ("cover_letter_short", "ALTER TABLE applications ADD COLUMN cover_letter_short TEXT"),
        ("cover_letter_full", "ALTER TABLE applications ADD COLUMN cover_letter_full TEXT"),
        ("priority_score", "ALTER TABLE applications ADD COLUMN priority_score INTEGER"),
        (
            "auto_saved",
            add_boolean_column_sql("applications", "auto_saved", default=False),
        ),
        ("job_url", "ALTER TABLE applications ADD COLUMN job_url VARCHAR(2000)"),
        (
            "application_status",
            "ALTER TABLE applications ADD COLUMN application_status VARCHAR(32) NOT NULL DEFAULT 'saved'",
        ),
        ("status_reason", "ALTER TABLE applications ADD COLUMN status_reason VARCHAR(500)"),
    ]

    with engine.begin() as connection:
        for column_name, statement in migrations:
            if column_name not in existing:
                connection.execute(text(statement))

    existing = {column["name"] for column in inspector.get_columns("applications")}
    if "application_status" in existing and "stage" in existing:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE applications SET application_status = stage "
                    "WHERE application_status IS NULL OR application_status = ''"
                )
            )
            connection.execute(
                text(
                    "UPDATE applications SET application_status = 'saved' "
                    "WHERE application_status NOT IN ("
                    "'saved','needs_resume_update','needs_cover_letter',"
                    "'ready_to_apply','applied','interview','offer','rejected'"
                    ")"
                )
            )
            connection.execute(
                text(
                    "UPDATE applications SET status_reason = 'Saved to your pipeline' "
                    "WHERE status_reason IS NULL OR status_reason = ''"
                )
            )

    _backfill_application_pipeline_statuses()


def _backfill_application_pipeline_statuses() -> None:
    """Normalize application_status / status_reason for existing rows at startup."""
    import logging

    from sqlalchemy import inspect
    from sqlalchemy.orm import Session

    logger = logging.getLogger(__name__)
    inspector = inspect(engine)
    if "applications" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("applications")}
    if "application_status" not in existing:
        return

    from app.services.application_status_service import backfill_all_applications

    try:
        with Session(engine) as db:
            updated = backfill_all_applications(db, evaluate_readiness=True)
            if updated:
                logger.info(
                    "Backfilled application pipeline status for %s row(s)",
                    updated,
                )
    except Exception:
        logger.exception("Application pipeline status backfill failed")


def _ensure_alert_schema_columns() -> None:
    """Add alert delivery columns when upgrading an existing database."""
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    if "job_alerts" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("job_alerts")}
    migrations: list[str] = []
    if "delivery_mode" not in existing:
        migrations.append(
            "ALTER TABLE job_alerts ADD COLUMN delivery_mode VARCHAR(20) NOT NULL DEFAULT 'instant'"
        )
    if "digest_hour" not in existing:
        migrations.append(
            "ALTER TABLE job_alerts ADD COLUMN digest_hour VARCHAR(5) NOT NULL DEFAULT '08:00'"
        )
    if "last_digest_at" not in existing:
        migrations.append(
            "ALTER TABLE job_alerts ADD COLUMN last_digest_at TIMESTAMP WITH TIME ZONE"
        )

    if not migrations:
        return

    with engine.begin() as connection:
        for statement in migrations:
            try:
                connection.execute(text(statement))
            except Exception:
                # SQLite may reject TIMESTAMP WITH TIME ZONE — retry generic form.
                if "last_digest_at" in statement and "TIMESTAMP WITH TIME ZONE" in statement:
                    connection.execute(
                        text(
                            "ALTER TABLE job_alerts ADD COLUMN last_digest_at DATETIME"
                        )
                    )
                else:
                    raise

