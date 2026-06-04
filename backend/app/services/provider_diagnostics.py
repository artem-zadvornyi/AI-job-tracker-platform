"""Provider fetch diagnostics and health tracking."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from app.services.country_targeting import distribution_bucket, infer_job_country_profile
from app.services.job_providers.base import NormalizedJob
from app.services.search_pipeline_stats import PipelineFilterStats

ProviderStatus = Literal[
    "success",
    "empty",
    "timeout",
    "http_error",
    "blocked",
    "disabled",
    "error",
]


@dataclass
class ProviderFetchOutcome:
    key: str
    display_name: str
    jobs: list[NormalizedJob] = field(default_factory=list)
    status: ProviderStatus = "empty"
    message: str | None = None
    profesia_detail: object | None = None


@dataclass
class ProviderCountryDiagnostics:
    provider: str
    jobs_fetched: int = 0
    slovakia: int = 0
    czechia: int = 0
    poland: int = 0
    remote_worldwide: int = 0


@dataclass
class ProviderPipelineStat:
    fetched: int = 0
    parsed: int = 0
    after_filtering: int = 0
    after_dedup: int = 0
    results_shown: int = 0
    status: ProviderStatus = "empty"
    message: str | None = None


@dataclass
class SearchDiagnostics:
    providers_active: int = 0
    providers_returned_jobs: int = 0
    raw_jobs_fetched: int = 0
    jobs_after_filtering: int = 0
    jobs_after_dedupe: int = 0
    results_shown: int = 0
    total_jobs_found: int = 0
    country_distribution: dict[str, int] = field(default_factory=dict)
    slovakia_jobs_found_before_ranking: int = 0
    top_slovakia_before_ranking: list[object] = field(default_factory=list)
    provider_country_diagnostics: list[ProviderCountryDiagnostics] = field(
        default_factory=list
    )
    profesia_diagnostics: object | None = None
    pipeline_filter_stats: PipelineFilterStats = field(default_factory=PipelineFilterStats)
    provider_stats: dict[str, ProviderPipelineStat] = field(default_factory=dict)
    provider_health: dict[str, str] = field(default_factory=dict)


def classify_fetch_error(exc: Exception) -> tuple[ProviderStatus, str]:
    text = str(exc).lower()
    if isinstance(exc, TimeoutError) or "timed out" in text or "timeout" in text:
        return "timeout", "timeout"
    if "404" in text or "not found" in text:
        return "http_error", "404"
    if "403" in text or "401" in text:
        return "http_error", "403"
    if "blocked" in text or "captcha" in text:
        return "blocked", "blocked"
    return "error", str(exc).split(":")[-1].strip()[:80]


def health_label(status: ProviderStatus, message: str | None = None) -> str:
    if status == "success":
        return "ok"
    if status == "empty":
        return "empty"
    if status == "blocked":
        return "blocked"
    if status == "disabled":
        return "disabled"
    if status == "timeout":
        return "timeout"
    if status == "http_error":
        return message or "http_error"
    return "error"


def aggregate_fetch_outcomes(
    outcomes: list[ProviderFetchOutcome],
) -> tuple[list[str], dict[str, ProviderPipelineStat]]:
    """One error message per provider; seed pipeline stats from fetch."""
    errors: list[str] = []
    seen_error_keys: set[str] = set()
    stats: dict[str, ProviderPipelineStat] = {}

    for outcome in outcomes:
        stat = stats.setdefault(
            outcome.display_name,
            ProviderPipelineStat(status=outcome.status, message=outcome.message),
        )
        stat.fetched += len(outcome.jobs)

        if outcome.status == "success" or outcome.jobs:
            stat.status = "success"
            stat.message = None
        elif stat.status != "success":
            stat.status = outcome.status
            if outcome.message:
                stat.message = outcome.message

        if outcome.status in {"timeout", "http_error", "error", "disabled", "blocked"}:
            if outcome.message and outcome.key not in seen_error_keys:
                seen_error_keys.add(outcome.key)
                errors.append(f"{outcome.display_name}: {outcome.message}")

    return errors, stats


def build_provider_country_diagnostics(
    outcomes: list[ProviderFetchOutcome],
) -> list[ProviderCountryDiagnostics]:
    """Per-provider country counts from raw fetched jobs (before relevance gate)."""
    by_provider: dict[str, ProviderCountryDiagnostics] = {}

    for outcome in outcomes:
        entry = by_provider.setdefault(
            outcome.display_name,
            ProviderCountryDiagnostics(provider=outcome.display_name),
        )
        entry.jobs_fetched += len(outcome.jobs)
        for job in outcome.jobs:
            profile = infer_job_country_profile(job)
            bucket = distribution_bucket(profile.inferred_country)
            if bucket == "slovakia":
                entry.slovakia += 1
            elif bucket == "czechia":
                entry.czechia += 1
            elif bucket == "poland":
                entry.poland += 1
            elif bucket == "remote_worldwide":
                entry.remote_worldwide += 1

    return sorted(
        by_provider.values(),
        key=lambda row: row.jobs_fetched,
        reverse=True,
    )


def count_jobs_by_source(jobs: list[NormalizedJob]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for job in jobs:
        counts[job.source] = counts.get(job.source, 0) + 1
    return counts


def apply_pipeline_counts(
    stats: dict[str, ProviderPipelineStat],
    *,
    after_filtering: dict[str, int],
    after_dedup: dict[str, int],
    results_shown: dict[str, int] | None = None,
) -> None:
    for source, count in after_filtering.items():
        entry = stats.setdefault(source, ProviderPipelineStat())
        entry.after_filtering = count
    for source, count in after_dedup.items():
        entry = stats.setdefault(source, ProviderPipelineStat())
        entry.after_dedup = count
    if results_shown:
        for source, count in results_shown.items():
            entry = stats.setdefault(source, ProviderPipelineStat())
            entry.results_shown = count


def apply_profesia_parsed_counts(
    stats: dict[str, ProviderPipelineStat],
    outcomes: list[ProviderFetchOutcome],
) -> None:
    """Set parsed job counts for Profesia from fetch diagnostics."""
    for outcome in outcomes:
        if outcome.key != "profesia" or not outcome.profesia_detail:
            continue
        detail = outcome.profesia_detail
        parsed = getattr(detail, "total_parsed_unique", 0)
        entry = stats.setdefault(outcome.display_name, ProviderPipelineStat())
        entry.parsed = max(entry.parsed, parsed)


def build_search_diagnostics(
    *,
    providers_active: int,
    stats: dict[str, ProviderPipelineStat],
    raw_jobs_fetched: int,
    jobs_after_filtering: int,
    jobs_after_dedupe: int,
    results_shown: int,
    total_jobs_found: int = 0,
    country_distribution: dict[str, int] | None = None,
    slovakia_jobs_found_before_ranking: int = 0,
    top_slovakia_before_ranking: list[object] | None = None,
    provider_country_diagnostics: list[ProviderCountryDiagnostics] | None = None,
    profesia_diagnostics: object | None = None,
    pipeline_filter_stats: PipelineFilterStats | None = None,
) -> SearchDiagnostics:
    providers_returned_jobs = sum(
        1 for stat in stats.values() if stat.fetched > 0 or stat.after_dedup > 0
    )
    health = {
        name: health_label(stat.status, stat.message)
        for name, stat in stats.items()
    }
    return SearchDiagnostics(
        providers_active=providers_active,
        providers_returned_jobs=providers_returned_jobs,
        raw_jobs_fetched=raw_jobs_fetched,
        jobs_after_filtering=jobs_after_filtering,
        jobs_after_dedupe=jobs_after_dedupe,
        results_shown=results_shown,
        total_jobs_found=total_jobs_found or jobs_after_filtering,
        country_distribution=country_distribution or {},
        slovakia_jobs_found_before_ranking=slovakia_jobs_found_before_ranking,
        top_slovakia_before_ranking=top_slovakia_before_ranking or [],
        provider_country_diagnostics=provider_country_diagnostics or [],
        profesia_diagnostics=profesia_diagnostics,
        pipeline_filter_stats=pipeline_filter_stats or PipelineFilterStats(),
        provider_stats=stats,
        provider_health=health,
    )
