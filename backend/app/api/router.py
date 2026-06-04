"""
Top-level API router.

Aggregates every feature router into a single object that `main.py`
mounts on the FastAPI app. Adding a new feature means writing a new
module under `routes/` and registering it here — `main.py` never has
to change.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.routes import (
    alerts,
    analytics,
    applications,
    auth,
    dashboard,
    job_preferences,
    jobs,
    profile,
    resumes,
    telegram,
)

api_router = APIRouter()


@api_router.get("/health", tags=["health"], summary="Liveness probe")
def health() -> dict[str, str]:
    """Lightweight health check used by uptime monitors and CI."""
    return {"status": "ok"}


api_router.include_router(alerts.router)
api_router.include_router(telegram.router)
api_router.include_router(dashboard.router)
api_router.include_router(applications.router)
api_router.include_router(jobs.router)
api_router.include_router(job_preferences.router)
api_router.include_router(resumes.router)
api_router.include_router(analytics.router)
api_router.include_router(profile.router)
api_router.include_router(auth.router)
