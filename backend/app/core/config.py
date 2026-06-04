"""
Application configuration.

Settings are loaded from environment variables (and a `.env` file when
present) via pydantic-settings. Every cross-cutting knob the backend
exposes lives here so the rest of the code never reads `os.environ`
directly.
"""

from __future__ import annotations

import json
from typing import Annotated

from pydantic import AliasChoices, BeforeValidator, Field
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _parse_frontend_origins(value: object) -> list[str]:
    """
    Accept comma-separated or JSON-array env values for FRONTEND_ORIGINS.

    Examples:
      http://localhost:3000,http://frontend:3000
      ["http://localhost:3000","http://frontend:3000"]
    """
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return []
        if stripped.startswith("["):
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    "FRONTEND_ORIGINS must be comma-separated or a JSON array"
                ) from exc
            if not isinstance(parsed, list):
                raise ValueError("FRONTEND_ORIGINS JSON value must be an array")
            return [str(item).strip() for item in parsed if str(item).strip()]
        return [item.strip() for item in stripped.split(",") if item.strip()]
    raise ValueError(f"Unsupported FRONTEND_ORIGINS value: {value!r}")


class Settings(BaseSettings):
    """Strongly-typed application settings."""

    # Display name and version surfaced through FastAPI / OpenAPI docs.
    PROJECT_NAME: str = "AI Job Tracker API"
    API_VERSION: str = "0.1.0"

    # development | staging | production. Used for env-specific behavior.
    ENVIRONMENT: str = "development"

    # JWT auth configuration.
    # IMPORTANT: Override SECRET_KEY in production.
    SECRET_KEY: str = "dev-only-change-me"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days

    # Database. Default is SQLite for quick local dev. For Postgres (e.g. Docker
    # Compose), set DATABASE_URL to a Postgres DSN.
    DATABASE_URL: str = "sqlite:///./ai_job_tracker.db"

    # Origins allowed to call the API via CORS. Env may be comma-separated or
    # a JSON array (NoDecode prevents pydantic-settings from JSON-parsing first).
    FRONTEND_ORIGINS: Annotated[
        list[str],
        NoDecode,
        BeforeValidator(_parse_frontend_origins),
    ] = [
        "http://localhost:3000",
        "http://localhost:3001",
        # docker compose service hostname
        "http://frontend:3000",
    ]

    # Telegram job alerts
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_BOT_USERNAME: str = ""
    ALERTS_ENABLED: bool = True
    ALERT_CHECK_INTERVAL_MINUTES: int = 5

    # Public frontend URL for Telegram inline buttons (must be HTTPS in production).
    # Leave empty or set to localhost in local dev — alerts still send without buttons.
    APP_PUBLIC_URL: str = Field(
        default="",
        validation_alias=AliasChoices("APP_PUBLIC_URL", "NEXT_PUBLIC_SITE_URL"),
    )

    @property
    def telegram_bot_configured(self) -> bool:
        return bool(self.TELEGRAM_BOT_TOKEN.strip())

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

# Module-level singleton. Import as `from app.core.config import settings`.
settings = Settings()
