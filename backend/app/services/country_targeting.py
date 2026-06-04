"""
Country inference, strict Slovakia filtering, and search-mode ranking boosts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.services.job_providers.base import NormalizedJob
from app.services.job_providers.inference import (
    AUSTRIA_MARKERS,
    CZECHIA_MARKERS,
    EUROPE_MARKERS,
    GERMANY_MARKERS,
    POLAND_MARKERS,
    SLOVAKIA_MARKERS,
    USA_MARKERS,
    WORLDWIDE_MARKERS,
    infer_region,
    is_remote_for_country,
    matches_target_country,
)

InferredCountry = Literal[
    "slovakia",
    "czechia",
    "poland",
    "austria",
    "germany",
    "europe",
    "worldwide",
    "usa",
    "unknown",
]

SearchModeCountry = Literal[
    "slovakia_only",
    "slovakia_priority",
    "everywhere_slovakia_priority",
    "europe_priority",
    "worldwide_remote",
    "strict_slovakia",
]

EXTRA_SLOVAKIA_MARKERS = (
    "slovak republic",
    "slovenská republika",
    "slovenska republika",
    "banská bystrica",
    "banska bystrica",
)

EXTRA_EUROPE_MARKERS = (
    "european union",
)

USA_ONLY_MARKERS = (
    "us only",
    "usa only",
    "u.s. only",
    "united states only",
    "us-only",
    "usa-only",
)

# Lower number = higher priority in Slovakia-priority sorting.
SLOVAKIA_PRIORITY_RANK: dict[InferredCountry, int] = {
    "slovakia": 1,
    "czechia": 2,
    "poland": 3,
    "austria": 4,
    "germany": 5,
    "europe": 6,
    "worldwide": 7,
    "usa": 8,
    "unknown": 9,
}

SLOVAKIA_PRIORITY_BONUS: dict[InferredCountry, int] = {
    "slovakia": 40,
    "czechia": 25,
    "poland": 20,
    "austria": 18,
    "germany": 15,
    "europe": 10,
    "worldwide": 3,
    "usa": 0,
    "unknown": 0,
}

USA_ONLY_PENALTY = -30

DISTRIBUTION_BUCKETS = (
    "slovakia",
    "czechia",
    "poland",
    "germany",
    "remote_worldwide",
    "unknown",
)


@dataclass(frozen=True)
class CountryProfile:
    inferred_country: InferredCountry
    country_rank: int
    country_reason: str
    is_remote_compatible: bool
    is_usa_only: bool


def _text_blob(location: str, haystack: str) -> str:
    return f" {location.lower()} {haystack.lower()} "


def _first_marker_hit(text: str, markers: tuple[str, ...]) -> str | None:
    for marker in markers:
        if marker in text:
            return marker
    return None


def detect_usa_only(location: str, haystack: str) -> bool:
    text = _text_blob(location, haystack)
    if any(marker in text for marker in USA_ONLY_MARKERS):
        return True
    if "remote" in text and any(marker in text for marker in USA_MARKERS):
        if "only" in text and ("us" in text or "usa" in text or "united states" in text):
            return True
    return False


def infer_inferred_country(
    *,
    location: str,
    haystack: str,
    region: str,
) -> tuple[InferredCountry, str]:
    text = _text_blob(location, haystack)
    sk_markers = SLOVAKIA_MARKERS + EXTRA_SLOVAKIA_MARKERS
    hit = _first_marker_hit(text, sk_markers)
    if hit or region == "slovakia":
        return "slovakia", f"matched Slovakia marker: {hit or region}"

    hit = _first_marker_hit(text, CZECHIA_MARKERS)
    if hit or region == "czechia":
        return "czechia", f"matched Czechia marker: {hit or region}"

    hit = _first_marker_hit(text, POLAND_MARKERS)
    if hit or region == "poland":
        return "poland", f"matched Poland marker: {hit or region}"

    hit = _first_marker_hit(text, AUSTRIA_MARKERS)
    if hit or region == "austria":
        return "austria", f"matched Austria marker: {hit or region}"

    hit = _first_marker_hit(text, GERMANY_MARKERS)
    if hit or region == "germany":
        return "germany", f"matched Germany marker: {hit or region}"

    eu_markers = EUROPE_MARKERS + EXTRA_EUROPE_MARKERS
    hit = _first_marker_hit(text, eu_markers)
    if hit or region == "europe":
        return "europe", f"matched Europe marker: {hit or region}"

    hit = _first_marker_hit(text, WORLDWIDE_MARKERS)
    if hit or region == "worldwide":
        return "worldwide", f"matched worldwide marker: {hit or region}"

    hit = _first_marker_hit(text, USA_MARKERS)
    if hit or region == "usa":
        return "usa", f"matched USA marker: {hit or region}"

    if "remote" in text:
        return "worldwide", "generic remote without country"

    return "unknown", "no country markers"


def is_remote_compatible_job(location: str, haystack: str, work_mode: str) -> bool:
    text = _text_blob(location, haystack)
    if work_mode == "remote":
        return True
    return any(
        term in text
        for term in ("remote", "work from home", "wfh", "hybrid", "work from anywhere")
    )


def infer_country_profile(
    *,
    location: str,
    haystack: str,
    region: str,
    work_mode: str,
) -> CountryProfile:
    inferred, reason = infer_inferred_country(
        location=location,
        haystack=haystack,
        region=region,
    )
    rank = SLOVAKIA_PRIORITY_RANK.get(inferred, 9)
    remote_ok = is_remote_compatible_job(location, haystack, work_mode)
    usa_only = detect_usa_only(location, haystack)
    if usa_only:
        reason = f"{reason}; USA-only remote"
    return CountryProfile(
        inferred_country=inferred,
        country_rank=rank,
        country_reason=reason,
        is_remote_compatible=remote_ok,
        is_usa_only=usa_only,
    )


def distribution_bucket(inferred_country: InferredCountry) -> str:
    if inferred_country in ("slovakia", "czechia", "poland", "germany"):
        return inferred_country
    if inferred_country == "worldwide":
        return "remote_worldwide"
    return "unknown"


@dataclass(frozen=True)
class CountryDistributionCounts:
    slovakia: int = 0
    czechia: int = 0
    poland: int = 0
    germany: int = 0
    remote_worldwide: int = 0
    unknown: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "slovakia": self.slovakia,
            "czechia": self.czechia,
            "poland": self.poland,
            "germany": self.germany,
            "remote_worldwide": self.remote_worldwide,
            "unknown": self.unknown,
        }


@dataclass(frozen=True)
class CountryJobPreview:
    title: str
    company: str
    location: str
    url: str
    relevance_score: int
    country_reason: str


def build_country_distribution(jobs: list[NormalizedJob]) -> CountryDistributionCounts:
    counts = CountryDistributionCounts()
    tally = counts.as_dict()
    for job in jobs:
        profile = infer_job_country_profile(job)
        bucket = distribution_bucket(profile.inferred_country)
        tally[bucket] += 1
    return CountryDistributionCounts(**tally)


def top_slovakia_jobs_before_ranking(
    scored: list[tuple[int, NormalizedJob, object]],
    *,
    limit: int = 20,
) -> list[CountryJobPreview]:
    """Slovakia jobs sorted by keyword relevance only (no country/salary ranking bonuses)."""
    slovakia_rows: list[tuple[int, NormalizedJob, CountryProfile]] = []
    for _, job, assessment in scored:
        profile = infer_job_country_profile(job)
        if profile.inferred_country != "slovakia":
            continue
        relevance = int(getattr(assessment, "final_relevance_score", 0))
        slovakia_rows.append((relevance, job, profile))

    slovakia_rows.sort(key=lambda row: row[0], reverse=True)
    previews: list[CountryJobPreview] = []
    for relevance, job, profile in slovakia_rows[:limit]:
        previews.append(
            CountryJobPreview(
                title=job.title,
                company=job.company,
                location=job.location,
                url=job.url,
                relevance_score=relevance,
                country_reason=profile.country_reason,
            )
        )
    return previews


def infer_job_country_profile(job: NormalizedJob) -> CountryProfile:
    haystack = (
        f"{job.title} {job.description} {' '.join(job.tags)} "
        f"{job.location} {job.company}"
    )
    region = infer_region(job.location, haystack)
    if job.region and job.region != "unknown":
        region = job.region
    return infer_country_profile(
        location=job.location,
        haystack=haystack,
        region=region,
        work_mode=job.work_mode,
    )


def passes_slovakia_only(job: NormalizedJob) -> bool:
    """Slovakia on-site/hybrid, or remote explicitly tied to Slovakia — not generic worldwide."""
    haystack = (
        f"{job.title} {job.description} {' '.join(job.tags)} "
        f"{job.location} {job.company}"
    ).lower()
    text = f" {job.location.lower()} {haystack} "

    if matches_target_country(job.location, haystack, job.region, "slovakia"):
        is_remote = job.work_mode == "remote" or "remote" in text
        if not is_remote:
            return True
        if is_remote_for_country(job.location, haystack, "slovakia"):
            return True
        if _first_marker_hit(text, SLOVAKIA_MARKERS + EXTRA_SLOVAKIA_MARKERS):
            return True
        return False

    return is_remote_for_country(job.location, haystack, "slovakia")


def country_score_bonus(
    search_mode: str,
    profile: CountryProfile,
    *,
    priority_country: str | None,
) -> int:
    mode = search_mode
    if mode in ("slovakia_only", "strict_slovakia"):
        return 0

    if mode in ("slovakia_priority", "everywhere_slovakia_priority") or (
        priority_country == "slovakia"
    ):
        bonus = SLOVAKIA_PRIORITY_BONUS.get(profile.inferred_country, 0)
        if profile.is_usa_only:
            bonus += USA_ONLY_PENALTY
        return bonus

    if mode == "europe_priority" or priority_country == "europe":
        if profile.inferred_country in (
            "slovakia",
            "czechia",
            "poland",
            "austria",
            "germany",
            "europe",
        ):
            return 25
        if profile.inferred_country == "worldwide":
            return 3
        if profile.is_usa_only or profile.inferred_country == "usa":
            return USA_ONLY_PENALTY
        return 0

    if mode == "worldwide_remote":
        if profile.is_remote_compatible:
            return 2
        return 0

    return 0

