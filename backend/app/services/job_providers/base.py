"""
Base types and interface for multi-source job providers.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass(frozen=True)
class NormalizedJob:
    """Provider-agnostic job record before filtering and ranking."""

    id: str
    title: str
    company: str
    location: str
    salary: str | None
    source: str
    url: str
    description: str
    tags: list[str] = field(default_factory=list)
    work_mode: str = "unknown"
    region: str = "unknown"
    seniority: str = "unknown"
    posted_date: str | None = None
    salary_raw: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    currency: str | None = None
    salary_period: str = "unknown"


class JobProvider(ABC):
    """Fetches jobs from a single external source."""

    name: str
    source_key: str
    last_fetch_status: str = "empty"
    last_fetch_message: str | None = None

    def _set_fetch_status(self, status: str, message: str | None = None) -> None:
        self.last_fetch_status = status
        self.last_fetch_message = message

    @abstractmethod
    def fetch_jobs(
        self,
        *,
        keyword: str | None = None,
        limit: int = 100,
        location_slug: str | None = None,
    ) -> list[NormalizedJob]:
        """Return normalized jobs. Raise on hard failure."""
