"""
FastAPI application entrypoint.

Kept intentionally tiny — just construct the app, attach middleware,
mount the router. Anything more belongs in a dedicated module.
"""

from __future__ import annotations

from fastapi import FastAPI

from app.api.router import api_router
from app.core.config import settings
from app.core.cors import setup_cors
from app.db import init_db


def create_app() -> FastAPI:
    """Factory used by uvicorn and by tests."""
    app = FastAPI(
        title=settings.PROJECT_NAME,
        version=settings.API_VERSION,
        description=(
            "Backend for the AI Job Tracker SaaS. Serves the JSON contracts "
            "consumed by the Next.js frontend in `../frontend`."
        ),
    )
    setup_cors(app)
    app.include_router(api_router)
    init_db()
    return app


app = create_app()
