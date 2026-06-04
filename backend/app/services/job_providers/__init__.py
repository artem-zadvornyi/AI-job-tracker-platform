"""
Multi-source job provider registry.
"""

from __future__ import annotations

from app.services.job_providers.arbeitnow_provider import ArbeitnowProvider
from app.services.job_providers.base import JobProvider, NormalizedJob
from app.services.job_providers.eu_startup_jobs_provider import EUStartupJobsProvider
from app.services.job_providers.himalayas_provider import HimalayasProvider
from app.services.job_providers.jobicy_provider import JobicyProvider
from app.services.job_providers.justjoinit_provider import JustJoinITProvider
from app.services.job_providers.nofluffjobs_provider import NoFluffJobsProvider
from app.services.job_providers.profesia_provider import ProfesiaProvider
from app.services.job_providers.remotive_provider import RemotiveProvider
from app.services.job_providers.remoteok_provider import RemoteOKProvider
from app.services.job_providers.startup_jobs_provider import StartupJobsBoardProvider
from app.services.job_providers.startupjobs_provider import StartupJobsProvider
from app.services.job_providers.wellfound_provider import WellfoundProvider
from app.services.job_providers.weworkremotely_provider import WeWorkRemotelyProvider

REMOTE_SOURCE_KEYS = (
    "remotive",
    "remoteok",
    "arbeitnow",
    "jobicy",
    "weworkremotely",
    "himalayas",
    "wellfound",
    "startup_jobs",
)
EUROPE_SOURCE_KEYS = (
    "profesia",
    "nofluffjobs",
    "justjoinit",
    "startupjobs",
    "eu_startup_jobs",
    "arbeitnow",
)
STARTUP_SOURCE_KEYS = (
    "wellfound",
    "startupjobs",
    "startup_jobs",
    "eu_startup_jobs",
    "jobicy",
    "himalayas",
)
SLOVAKIA_SOURCE_KEYS = ("profesia",)

ALL_PROVIDERS: dict[str, JobProvider] = {
    "remotive": RemotiveProvider(),
    "remoteok": RemoteOKProvider(),
    "arbeitnow": ArbeitnowProvider(),
    "jobicy": JobicyProvider(),
    "profesia": ProfesiaProvider(),
    "weworkremotely": WeWorkRemotelyProvider(),
    "himalayas": HimalayasProvider(),
    "wellfound": WellfoundProvider(),
    "eu_startup_jobs": EUStartupJobsProvider(),
    "startupjobs": StartupJobsProvider(),
    "startup_jobs": StartupJobsBoardProvider(),
    "nofluffjobs": NoFluffJobsProvider(),
    "justjoinit": JustJoinITProvider(),
}

DEFAULT_SOURCE_KEYS = (
    *REMOTE_SOURCE_KEYS,
    "profesia",
    "nofluffjobs",
    "justjoinit",
    "startupjobs",
)

SOURCE_PRESETS: dict[str, tuple[str, ...]] = {
    "all": DEFAULT_SOURCE_KEYS,
    "remote": REMOTE_SOURCE_KEYS,
    "europe": (
        *EUROPE_SOURCE_KEYS,
        "remotive",
        "remoteok",
        "jobicy",
        "himalayas",
        "weworkremotely",
    ),
    "startup": STARTUP_SOURCE_KEYS,
    "slovakia": SLOVAKIA_SOURCE_KEYS,
    "profesia": SLOVAKIA_SOURCE_KEYS,
    "jobicy": ("jobicy",),
}

__all__ = [
    "ALL_PROVIDERS",
    "DEFAULT_SOURCE_KEYS",
    "EUROPE_SOURCE_KEYS",
    "REMOTE_SOURCE_KEYS",
    "SLOVAKIA_SOURCE_KEYS",
    "STARTUP_SOURCE_KEYS",
    "SOURCE_PRESETS",
    "JobProvider",
    "NormalizedJob",
    "ArbeitnowProvider",
    "EUStartupJobsProvider",
    "HimalayasProvider",
    "JobicyProvider",
    "JustJoinITProvider",
    "NoFluffJobsProvider",
    "ProfesiaProvider",
    "RemotiveProvider",
    "RemoteOKProvider",
    "StartupJobsBoardProvider",
    "StartupJobsProvider",
    "WeWorkRemotelyProvider",
    "WellfoundProvider",
]
