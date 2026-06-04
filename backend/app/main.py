"""
FastAPI application entrypoint.

Kept intentionally tiny — just construct the app, attach middleware,
mount the router. Anything more belongs in a dedicated module.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.router import api_router
from app.core.config import settings
from app.core.cors import setup_cors
from app.db import init_db

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = None
    bot_task = None

    if settings.ALERTS_ENABLED:
        from app.services.alert_scheduler import start_scheduler, stop_scheduler

        scheduler = start_scheduler()
    else:
        logger.info("Job alerts disabled via ALERTS_ENABLED=false")

    if settings.telegram_bot_configured:
        from app.telegram.bot import start_bot_polling, stop_bot_polling

        bot_task = start_bot_polling()
    else:
        logger.info("Telegram bot token not configured; bot polling skipped")

    yield

    if scheduler is not None:
        from app.services.alert_scheduler import stop_scheduler

        stop_scheduler(scheduler)
    if bot_task is not None:
        from app.telegram.bot import stop_bot_polling

        await stop_bot_polling(bot_task)


def create_app() -> FastAPI:
    """Factory used by uvicorn and by tests."""
    app = FastAPI(
        title=settings.PROJECT_NAME,
        version=settings.API_VERSION,
        description=(
            "Backend for the AI Job Tracker SaaS. Serves the JSON contracts "
            "consumed by the Next.js frontend in `../frontend`."
        ),
        lifespan=lifespan,
    )
    setup_cors(app)
    app.include_router(api_router)
    init_db()
    return app


app = create_app()
