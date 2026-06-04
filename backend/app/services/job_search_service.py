"""
Multi-source job search — fetch, strict relevance gate, rank, deduplicate.
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from typing import Literal
from urllib.error import URLError

from app.core.config import settings
from app.services.job_display import format_posted_date, sanitize_salary_fields
from app.services.provider_diagnostics import (
    ProviderFetchOutcome,
    aggregate_fetch_outcomes,
    apply_pipeline_counts,
    apply_profesia_parsed_counts,
    build_provider_country_diagnostics,
    build_search_diagnostics,
    classify_fetch_error,
    count_jobs_by_source,
)
from app.services.search_pipeline_stats import PipelineFilterStats
from app.services.salary_normalizer import (
    ParsedSalary,
    build_parsed_salary,
    enrich_job_salary,
    format_salary_display,
    salary_meets_minimum,
)
from app.services.job_providers.eu_startup_jobs_provider import (
    eu_startup_jobs_disable_reason,
    is_eu_startup_jobs_disabled,
)
from app.schemas.job import (
    CountryDiagnosticJob,
    CountryDistribution,
    PipelineFilterStats as PipelineFilterStatsSchema,
    ProfesiaFetchDiagnostics,
    ProfesiaRequestDiagnostics,
    ProviderCountryDiagnostics,
    ProviderStat,
    SearchDiagnostics,
)
from app.services.job_providers import (
    ALL_PROVIDERS,
    DEFAULT_SOURCE_KEYS,
    SOURCE_PRESETS,
)
from app.services.job_providers.base import NormalizedJob
from app.services.country_targeting import (
    CountryDistributionCounts,
    build_country_distribution,
    country_score_bonus,
    infer_job_country_profile,
    passes_slovakia_only,
    top_slovakia_jobs_before_ranking,
)
from app.services.job_providers.inference import (
    SLOVAKIA_MARKERS,
    is_irrelevant_role,
    is_remote_for_country,
    matches_target_country,
)
from app.services.job_relevance import (
    RelevanceAssessment,
    assess_job_relevance,
    detect_query_intent,
    get_fallback_keywords,
)
from app.schemas.job import JobSearchFilters, JobSearchResponse, JobSearchResult

MAX_RESULTS = 100
MIN_RESULTS_BEFORE_FALLBACK = 8
MAX_KEYWORDS = 12

RegionFilter = Literal["everywhere", "europe", "usa", "worldwide", "slovakia"]
WorkModeFilter = Literal["remote", "hybrid", "onsite", "any"]
SeniorityFilter = Literal["junior", "mid", "senior", "any"]
SearchModeFilter = Literal[
    "everywhere_slovakia_priority",
    "slovakia_only",
    "bratislava_hybrid",
    "europe_remote",
    "worldwide_remote",
    "europe_priority",
    "slovakia_priority",
    "germany_priority",
    "usa_priority",
    "strict_slovakia",
    "strict_germany",
    "strict_usa",
]
SourcePresetFilter = Literal["all", "remote", "europe", "startup", "slovakia", "profesia", "jobicy"]
TargetCountryFilter = Literal[
    "slovakia",
    "czechia",
    "germany",
    "austria",
    "europe",
    "usa",
    "worldwide",
]
SalaryPeriodFilter = Literal["year", "month", "hour", "unknown", "any"]
SalaryCurrencyFilter = Literal["EUR", "USD", "GBP", "any"]


@dataclass(frozen=True)
class SalaryFilterConfig:
    min_salary: float | None
    currency: SalaryCurrencyFilter
    period: SalaryPeriodFilter
    include_unknown: bool


@dataclass(frozen=True)
class ResolvedSearchContext:
    region: RegionFilter
    work_mode: WorkModeFilter
    location_slug: str | None
    strict_country: TargetCountryFilter | None
    priority_country: TargetCountryFilter | None


def _job_haystack(job: NormalizedJob) -> str:
    return (
        f"{job.title} {job.description} {' '.join(job.tags)} "
        f"{job.location} {job.company}"
    ).lower()


def _is_slovakia_job(job: NormalizedJob) -> bool:
    haystack = _job_haystack(job)
    return job.region == "slovakia" or any(marker in haystack for marker in SLOVAKIA_MARKERS)


def _job_matches_country(job: NormalizedJob, target: TargetCountryFilter) -> bool:
    haystack = _job_haystack(job)
    return matches_target_country(job.location, haystack, job.region, target)


def _passes_strict_country(job: NormalizedJob, target: TargetCountryFilter) -> bool:
    haystack = _job_haystack(job)
    if _job_matches_country(job, target):
        return True
    return is_remote_for_country(job.location, haystack, target)


def _has_known_salary(job: NormalizedJob) -> bool:
    return job.salary_min is not None or job.salary_max is not None


def _job_parsed_salary(job: NormalizedJob) -> ParsedSalary:
    return ParsedSalary(
        salary_raw=job.salary_raw or job.salary,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        currency=job.currency,  # type: ignore[arg-type]
        salary_period=job.salary_period,  # type: ignore[arg-type]
    )


def _passes_salary_filter(job: NormalizedJob, salary_filter: SalaryFilterConfig) -> bool:
    if salary_filter.min_salary is None:
        return True
    if not _has_known_salary(job):
        return salary_filter.include_unknown
    filter_currency = (
        None if salary_filter.currency == "any" else salary_filter.currency
    )
    filter_period: SalaryPeriodFilter = (
        "year" if salary_filter.period == "any" else salary_filter.period
    )
    return salary_meets_minimum(
        _job_parsed_salary(job),
        min_salary=salary_filter.min_salary,
        filter_currency=filter_currency,
        filter_period=filter_period,
    )


def _matches_region(job: NormalizedJob, region: RegionFilter) -> bool:
    if region == "everywhere":
        return True
    if region == "slovakia":
        return _is_slovakia_job(job)
    if region == "worldwide":
        return job.region in ("worldwide", "unknown", "slovakia") or "worldwide" in job.location.lower()
    if region == "europe":
        return job.region in ("europe", "worldwide", "unknown", "slovakia") or any(
            m in _job_haystack(job)
            for m in ("europe", "eu", "emea", "uk", "germany", "berlin", "london")
        )
    if region == "usa":
        return job.region in ("usa", "worldwide", "unknown") or any(
            m in _job_haystack(job)
            for m in ("usa", "united states", " us ", "north america")
        )
    return True


def _matches_work_mode(job: NormalizedJob, work_mode: WorkModeFilter) -> bool:
    if work_mode == "any":
        return True
    if job.work_mode == work_mode:
        return True
    haystack = _job_haystack(job)
    if work_mode == "remote":
        return "remote" in haystack or job.work_mode == "remote"
    if work_mode == "hybrid":
        return "hybrid" in haystack or job.work_mode == "hybrid"
    if work_mode == "onsite":
        return job.work_mode == "onsite" or any(
            t in haystack for t in ("on-site", "onsite", "on site", "in-office")
        )
    return True


def _matches_seniority(job: NormalizedJob, seniority: SeniorityFilter) -> bool:
    if seniority == "any":
        return True
    if job.seniority == seniority:
        return True
    title_hay = f"{job.title} {job.description}".lower()
    if seniority == "junior":
        return any(
            t in title_hay
            for t in ("junior", "entry", "graduate", "intern", "trainee")
        )
    if seniority == "mid":
        return any(
            t in title_hay
            for t in ("mid", "developer", "software engineer", "engineer")
        ) and "senior" not in title_hay
    if seniority == "senior":
        return any(
            t in title_hay for t in ("senior", "staff", "lead", "principal")
        )
    return True


def _filter_bonus(
    job: NormalizedJob,
    *,
    region: RegionFilter,
    work_mode: WorkModeFilter,
    seniority: SeniorityFilter,
    context: ResolvedSearchContext,
    salary_filter: SalaryFilterConfig,
    search_mode: SearchModeFilter,
) -> int:
    bonus = 0
    if region != "everywhere" and _matches_region(job, region):
        bonus += 4
    if work_mode != "any" and _matches_work_mode(job, work_mode):
        bonus += 4
    if seniority != "any" and _matches_seniority(job, seniority):
        bonus += 5

    profile = infer_job_country_profile(job)
    bonus += country_score_bonus(
        search_mode,
        profile,
        priority_country=context.priority_country,
    )

    if salary_filter.min_salary is not None:
        if _has_known_salary(job):
            if _passes_salary_filter(job, salary_filter):
                bonus += 15
        elif salary_filter.include_unknown:
            bonus -= 8

    if seniority == "junior" and job.seniority == "junior":
        bonus += 5
    return bonus


def resolve_search_context(
    *,
    search_mode: SearchModeFilter,
    region: RegionFilter,
    work_mode: WorkModeFilter,
    target_country: TargetCountryFilter | None = None,
) -> ResolvedSearchContext:
    if search_mode in ("slovakia_only", "strict_slovakia"):
        return ResolvedSearchContext(
            region="everywhere",
            work_mode="any",
            location_slug=None,
            strict_country="slovakia",
            priority_country=None,
        )
    if search_mode == "strict_germany":
        return ResolvedSearchContext(
            region="everywhere",
            work_mode="any",
            location_slug=None,
            strict_country="germany",
            priority_country=None,
        )
    if search_mode == "strict_usa":
        return ResolvedSearchContext(
            region="everywhere",
            work_mode="any",
            location_slug=None,
            strict_country="usa",
            priority_country=None,
        )
    if search_mode == "bratislava_hybrid":
        return ResolvedSearchContext(
            region="slovakia",
            work_mode="hybrid",
            location_slug="bratislavsky-kraj",
            strict_country=None,
            priority_country="slovakia",
        )
    if search_mode == "europe_remote":
        return ResolvedSearchContext(
            region="europe",
            work_mode="remote",
            location_slug=None,
            strict_country=None,
            priority_country="europe",
        )
    if search_mode == "worldwide_remote":
        return ResolvedSearchContext(
            region="worldwide",
            work_mode="remote",
            location_slug=None,
            strict_country=None,
            priority_country="worldwide",
        )
    if search_mode == "europe_priority":
        return ResolvedSearchContext(
            region="everywhere",
            work_mode=work_mode,
            location_slug=None,
            strict_country=None,
            priority_country="europe",
        )
    if search_mode in ("everywhere_slovakia_priority", "slovakia_priority"):
        return ResolvedSearchContext(
            region=region if region != "slovakia" else "everywhere",
            work_mode=work_mode,
            location_slug=None,
            strict_country=None,
            priority_country="slovakia",
        )
    if search_mode == "germany_priority":
        return ResolvedSearchContext(
            region="everywhere",
            work_mode=work_mode,
            location_slug=None,
            strict_country=None,
            priority_country="germany",
        )
    if search_mode == "usa_priority":
        return ResolvedSearchContext(
            region="everywhere",
            work_mode=work_mode,
            location_slug=None,
            strict_country=None,
            priority_country="usa",
        )

    return ResolvedSearchContext(
        region=region,
        work_mode=work_mode,
        location_slug=None,
        strict_country=None,
        priority_country=target_country,
    )


def parse_keywords(keyword: str | None, keywords: str | None) -> list[str]:
    parsed: list[str] = []
    seen: set[str] = set()

    if keywords:
        for chunk in re.split(r"[|,]", keywords):
            value = chunk.strip()
            key = value.lower()
            if value and key not in seen:
                seen.add(key)
                parsed.append(value)

    if keyword and keyword.strip():
        value = keyword.strip()
        key = value.lower()
        if key not in seen:
            parsed.insert(0, value)
            seen.add(key)

    return parsed[:MAX_KEYWORDS]


def _parse_sources(
    sources: str | None,
    source_preset: SourcePresetFilter | None = None,
) -> list[str]:
    if sources and sources.strip():
        keys = [part.strip().lower() for part in sources.split(",") if part.strip()]
        valid = [key for key in keys if key in ALL_PROVIDERS]
        if valid:
            return valid

    if source_preset and source_preset in SOURCE_PRESETS:
        return list(SOURCE_PRESETS[source_preset])

    if not sources or not sources.strip():
        return list(DEFAULT_SOURCE_KEYS)

    preset_key = sources.strip().lower()
    if preset_key in SOURCE_PRESETS:
        return list(SOURCE_PRESETS[preset_key])

    keys = [part.strip().lower() for part in sources.split(",") if part.strip()]
    valid = [key for key in keys if key in ALL_PROVIDERS]
    return valid or list(DEFAULT_SOURCE_KEYS)


def _normalize_url(url: str) -> str:
    return url.strip().rstrip("/").lower()


def _title_similarity(a: str, b: str) -> float:
    left = re.sub(r"\W+", " ", a.lower()).strip()
    right = re.sub(r"\W+", " ", b.lower()).strip()
    if not left or not right:
        return 0.0
    return SequenceMatcher(None, left, right).ratio()


def _deduplicate(
    scored: list[tuple[int, NormalizedJob, RelevanceAssessment]],
) -> list[tuple[int, NormalizedJob, RelevanceAssessment]]:
    by_url: dict[str, tuple[int, NormalizedJob, RelevanceAssessment]] = {}
    for score, job, assessment in scored:
        url_key = _normalize_url(job.url)
        existing = by_url.get(url_key)
        if existing is None or score > existing[0]:
            by_url[url_key] = (score, job, assessment)

    sorted_jobs = sorted(by_url.values(), key=lambda item: item[0], reverse=True)
    kept: list[tuple[int, NormalizedJob, RelevanceAssessment]] = []

    for score, job, assessment in sorted_jobs:
        replaced = False
        for index, (existing_score, existing, _) in enumerate(kept):
            if (
                existing.company.lower() == job.company.lower()
                and _title_similarity(existing.title, job.title) >= 0.88
            ):
                if score > existing_score:
                    kept[index] = (score, job, assessment)
                replaced = True
                break
        if not replaced:
            kept.append((score, job, assessment))

    return kept


def _include_relevance_debug() -> bool:
    env = settings.ENVIRONMENT.lower()
    return env in {"development", "dev", "local", "test"}


def _to_result(
    job: NormalizedJob,
    assessment: RelevanceAssessment,
    *,
    search_mode: SearchModeFilter,
    priority_country: TargetCountryFilter | None,
) -> JobSearchResult:
    relevance_reason = None
    if _include_relevance_debug():
        parts: list[str] = []
        if assessment.matched_keyword:
            parts.append(f"keyword: {assessment.matched_keyword}")
        if assessment.relevance_reason:
            parts.append(assessment.relevance_reason)
        if parts:
            relevance_reason = "; ".join(parts)

    salary, salary_raw, salary_min, salary_max, currency, salary_period = sanitize_salary_fields(
        salary=job.salary,
        salary_raw=job.salary_raw,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        currency=job.currency,
        salary_period=job.salary_period,
    )
    from app.services.salary_normalizer import finalize_parsed_salary, format_salary_display

    parsed = finalize_parsed_salary(
        salary=salary,
        salary_raw=salary_raw,
        salary_min=salary_min,
        salary_max=salary_max,
        currency=currency,
        salary_period=salary_period,
    )
    display_salary = format_salary_display(parsed) if salary_min or salary_max else salary
    if display_salary and display_salary.strip().isdigit():
        display_salary = None

    profile = infer_job_country_profile(job)
    country_bonus = country_score_bonus(
        search_mode,
        profile,
        priority_country=priority_country,
    )

    return JobSearchResult(
        id=job.id,
        title=job.title,
        company=job.company,
        location=job.location,
        salary=display_salary,
        salary_raw=salary_raw,
        salary_min=salary_min,
        salary_max=salary_max,
        currency=currency,
        salary_period=salary_period,  # type: ignore[arg-type]
        source=job.source,
        url=job.url,
        description=job.description,
        tags=job.tags[:8],
        work_mode=job.work_mode,
        region=job.region,
        seniority=job.seniority,
        posted_date=format_posted_date(job.posted_date),
        relevance_reason=relevance_reason,
        inferred_country=profile.inferred_country,
        country_rank=profile.country_rank,
        country_reason=profile.country_reason,
        is_remote_compatible=profile.is_remote_compatible,
        country_score_bonus=country_bonus,
    )


def _fetch_provider(
    key: str,
    *,
    keyword: str,
    location_slug: str | None,
) -> ProviderFetchOutcome:
    provider = ALL_PROVIDERS.get(key)
    if provider is None:
        return ProviderFetchOutcome(
            key=key,
            display_name=key,
            status="error",
            message=f"Unknown source: {key}",
        )

    if key == "eu_startup_jobs" and is_eu_startup_jobs_disabled():
        return ProviderFetchOutcome(
            key=key,
            display_name=provider.name,
            status="disabled",
            message=eu_startup_jobs_disable_reason() or "endpoint unavailable",
        )

    try:
        jobs = provider.fetch_jobs(
            keyword=keyword,
            limit=100,
            location_slug=location_slug,
        )
        jobs = [enrich_job_salary(job) for job in jobs]

        if key == "eu_startup_jobs" and is_eu_startup_jobs_disabled():
            return ProviderFetchOutcome(
                key=key,
                display_name=provider.name,
                status="http_error",
                message=eu_startup_jobs_disable_reason() or "404",
            )

        status = provider.last_fetch_status
        message = provider.last_fetch_message
        if jobs:
            status = "success"
        elif status not in {"blocked", "disabled", "http_error", "timeout", "error"}:
            status = "empty"

        profesia_detail = None
        if key == "profesia":
            profesia_detail = getattr(provider, "last_fetch_diagnostics", None)

        return ProviderFetchOutcome(
            key=key,
            display_name=provider.name,
            jobs=jobs,
            status=status,  # type: ignore[arg-type]
            message=message,
            profesia_detail=profesia_detail,
        )
    except (URLError, TimeoutError, ValueError, OSError) as exc:
        status, message = classify_fetch_error(exc)
        return ProviderFetchOutcome(
            key=key,
            display_name=provider.name,
            status=status,
            message=message,
        )


def _fetch_all_sources(
    source_keys: list[str],
    keyword: str,
    *,
    location_slug: str | None,
) -> tuple[list[NormalizedJob], list[str], list[ProviderFetchOutcome]]:
    all_jobs: list[NormalizedJob] = []
    sources_used: list[str] = []
    outcomes: list[ProviderFetchOutcome] = []

    with ThreadPoolExecutor(max_workers=max(len(source_keys), 1)) as executor:
        futures = {
            executor.submit(
                _fetch_provider,
                key,
                keyword=keyword,
                location_slug=location_slug,
            ): key
            for key in source_keys
        }
        for future in as_completed(futures):
            outcome = future.result()
            outcomes.append(outcome)
            if outcome.jobs:
                if outcome.display_name not in sources_used:
                    sources_used.append(outcome.display_name)
                all_jobs.extend(outcome.jobs)

    return all_jobs, sources_used, outcomes


def _collect_profesia_diagnostics(
    outcomes: list[ProviderFetchOutcome],
) -> object | None:
    """Use the Profesia session with the most parsed jobs (last fetch wins on tie)."""
    best: object | None = None
    best_count = -1
    for outcome in outcomes:
        if outcome.key != "profesia" or not outcome.profesia_detail:
            continue
        detail = outcome.profesia_detail
        count = getattr(detail, "total_parsed_unique", 0)
        if count >= best_count:
            best = detail
            best_count = count
    return best


def _pipeline_stats_to_schema(
    stats: PipelineFilterStats | None,
) -> PipelineFilterStatsSchema:
    if stats is None:
        return PipelineFilterStatsSchema()
    return PipelineFilterStatsSchema(
        raw_jobs_fetched=stats.raw_jobs_fetched,
        removed_irrelevant_role=stats.removed_irrelevant_role,
        removed_country_search_mode=stats.removed_country_search_mode,
        removed_salary=stats.removed_salary,
        removed_relevance=stats.removed_relevance,
        passed_gate=stats.passed_gate,
        removed_as_duplicates=stats.removed_as_duplicates,
        results_shown=stats.results_shown,
    )


def _profesia_diagnostics_to_schema(
    detail: object | None,
) -> ProfesiaFetchDiagnostics | None:
    from app.services.job_providers.profesia_diagnostics import (
        ProfesiaFetchDiagnostics as InternalProfesiaDiag,
        ProfesiaRequestDiagnostics as InternalProfesiaReq,
    )

    if detail is None or not isinstance(detail, InternalProfesiaDiag):
        return None
    return ProfesiaFetchDiagnostics(
        keywords_tried=list(detail.keywords_tried),
        requests=[
            ProfesiaRequestDiagnostics(
                request_url=req.request_url,
                http_status=req.http_status,
                raw_response_bytes=req.raw_response_bytes,
                parsed_jobs_count=req.parsed_jobs_count,
                sample_titles=list(req.sample_titles),
                sample_locations=list(req.sample_locations),
                error=req.error,
                search_term=req.search_term,
            )
            for req in detail.requests
            if isinstance(req, InternalProfesiaReq)
        ],
        total_parsed_unique=detail.total_parsed_unique,
        status=detail.status,
        error_summary=detail.error_summary,
    )


def _diagnostics_to_schema(
    diagnostics: object,
) -> SearchDiagnostics:
    from app.services.provider_diagnostics import SearchDiagnostics as InternalDiagnostics

    if not isinstance(diagnostics, InternalDiagnostics):
        return SearchDiagnostics()

    country_dist = diagnostics.country_distribution or {}
    top_sk = diagnostics.top_slovakia_before_ranking or []
    provider_country = diagnostics.provider_country_diagnostics or []
    profesia_diag = _profesia_diagnostics_to_schema(diagnostics.profesia_diagnostics)

    return SearchDiagnostics(
        providers_active=diagnostics.providers_active,
        providers_returned_jobs=diagnostics.providers_returned_jobs,
        raw_jobs_fetched=diagnostics.raw_jobs_fetched,
        jobs_after_filtering=diagnostics.jobs_after_filtering,
        jobs_after_dedupe=diagnostics.jobs_after_dedupe,
        results_shown=diagnostics.results_shown,
        total_jobs_found=diagnostics.total_jobs_found,
        slovakia_jobs_found_before_ranking=diagnostics.slovakia_jobs_found_before_ranking,
        country_distribution=CountryDistribution(
            slovakia=country_dist.get("slovakia", 0),
            czechia=country_dist.get("czechia", 0),
            poland=country_dist.get("poland", 0),
            germany=country_dist.get("germany", 0),
            remote_worldwide=country_dist.get("remote_worldwide", 0),
            unknown=country_dist.get("unknown", 0),
        ),
        top_slovakia_before_ranking=[
            CountryDiagnosticJob(
                title=preview.title,
                company=preview.company,
                location=preview.location,
                url=preview.url,
                relevance_score=preview.relevance_score,
                country_reason=preview.country_reason,
            )
            for preview in top_sk
        ],
        provider_country_diagnostics=[
            ProviderCountryDiagnostics(
                provider=row.provider,
                jobs_fetched=row.jobs_fetched,
                slovakia=row.slovakia,
                czechia=row.czechia,
                poland=row.poland,
                remote_worldwide=row.remote_worldwide,
            )
            for row in provider_country
        ],
        profesia_diagnostics=profesia_diag,
        pipeline_filter_stats=_pipeline_stats_to_schema(
            diagnostics.pipeline_filter_stats
        ),
        provider_stats={
            name: ProviderStat(
                fetched=stat.fetched,
                parsed=stat.parsed,
                after_filtering=stat.after_filtering,
                after_dedup=stat.after_dedup,
                results_shown=stat.results_shown,
                status=stat.status,
                message=stat.message,
            )
            for name, stat in diagnostics.provider_stats.items()
        },
        provider_health=diagnostics.provider_health,
    )


def _best_assessment(
    job: NormalizedJob,
    keywords: list[str],
) -> RelevanceAssessment | None:
    """OR semantics: pass if any keyword matches; keep the highest-scoring match."""
    best: RelevanceAssessment | None = None
    best_kw: str | None = None
    for kw in keywords:
        intent = detect_query_intent(kw)
        assessment = assess_job_relevance(job, kw, intent)
        if not assessment.passes_gate:
            continue
        if best is None or assessment.final_relevance_score > best.final_relevance_score:
            best = assessment
            best_kw = kw
    if best is None:
        return None

    reason = best.relevance_reason
    if best_kw:
        prefix = f"Best match: {best_kw}"
        reason = f"{prefix}; {reason}" if reason else prefix
    return replace(best, matched_keyword=best_kw, relevance_reason=reason)


def _gate_and_score_jobs(
    jobs: list[NormalizedJob],
    *,
    keywords: list[str],
    context: ResolvedSearchContext,
    seniority: SeniorityFilter,
    salary_filter: SalaryFilterConfig,
    search_mode: SearchModeFilter,
) -> tuple[list[tuple[int, NormalizedJob, RelevanceAssessment]], PipelineFilterStats]:
    by_url: dict[str, tuple[int, NormalizedJob, RelevanceAssessment]] = {}
    stats = PipelineFilterStats()

    for job in jobs:
        haystack = _job_haystack(job)
        if is_irrelevant_role(job.title, haystack):
            stats.removed_irrelevant_role += 1
            continue
        if context.strict_country == "slovakia":
            if not passes_slovakia_only(job):
                stats.removed_country_search_mode += 1
                continue
        elif context.strict_country and not _passes_strict_country(
            job, context.strict_country
        ):
            stats.removed_country_search_mode += 1
            continue
        if not _matches_region(job, context.region):
            stats.removed_country_search_mode += 1
            continue
        if not _matches_work_mode(job, context.work_mode):
            stats.removed_country_search_mode += 1
            continue
        if not _matches_seniority(job, seniority):
            stats.removed_country_search_mode += 1
            continue
        if not _passes_salary_filter(job, salary_filter):
            stats.removed_salary += 1
            continue

        assessment = _best_assessment(job, keywords)
        if assessment is None:
            stats.removed_relevance += 1
            continue

        total_score = assessment.final_relevance_score + _filter_bonus(
            job,
            region=context.region,
            work_mode=context.work_mode,
            seniority=seniority,
            context=context,
            salary_filter=salary_filter,
            search_mode=search_mode,
        )
        url_key = _normalize_url(job.url)
        existing = by_url.get(url_key)
        if existing is None or total_score > existing[0]:
            by_url[url_key] = (total_score, job, assessment)

    stats.passed_gate = len(by_url)
    return list(by_url.values()), stats


def search_jobs(
    *,
    keyword: str | None = None,
    keywords: str | None = None,
    region: RegionFilter = "everywhere",
    work_mode: WorkModeFilter = "any",
    seniority: SeniorityFilter = "any",
    sources: str | None = None,
    search_mode: SearchModeFilter = "everywhere_slovakia_priority",
    source_preset: SourcePresetFilter = "all",
    min_salary: float | None = None,
    salary_currency: SalaryCurrencyFilter = "any",
    salary_period: SalaryPeriodFilter = "any",
    include_unknown_salary: bool = True,
    target_country: TargetCountryFilter | None = None,
) -> JobSearchResponse:
    salary_filter = SalaryFilterConfig(
        min_salary=min_salary,
        currency=salary_currency,
        period=salary_period,
        include_unknown=include_unknown_salary,
    )
    keyword_list = parse_keywords(keyword, keywords)
    if not keyword_list:
        empty_diag = build_search_diagnostics(
            providers_active=0,
            stats={},
            raw_jobs_fetched=0,
            jobs_after_filtering=0,
            jobs_after_dedupe=0,
            results_shown=0,
            total_jobs_found=0,
            country_distribution=CountryDistributionCounts().as_dict(),
        )
        return JobSearchResponse(
            results=[],
            total=0,
            sources_used=[],
            source_errors=[],
            filters=JobSearchFilters(
                keyword="",
                keywords=[],
                region=region,
                work_mode=work_mode,
                seniority=seniority,
                sources=_parse_sources(sources, source_preset),
                search_mode=search_mode,
                source_preset=source_preset,
                min_salary=min_salary,
                salary_currency=salary_currency,
                salary_period=salary_period,
                include_unknown_salary=include_unknown_salary,
                target_country=target_country,
            ),
            relevance_by_url={},
            diagnostics=_diagnostics_to_schema(empty_diag),
        )

    source_keys = _parse_sources(sources, source_preset)
    context = resolve_search_context(
        search_mode=search_mode,
        region=region,
        work_mode=work_mode,
        target_country=target_country,
    )
    all_jobs: list[NormalizedJob] = []
    sources_used: list[str] = []
    fetch_outcomes: list[ProviderFetchOutcome] = []

    for kw in keyword_list:
        jobs, used, outcomes = _fetch_all_sources(
            source_keys,
            kw,
            location_slug=context.location_slug,
        )
        all_jobs.extend(jobs)
        fetch_outcomes.extend(outcomes)
        for name in used:
            if name not in sources_used:
                sources_used.append(name)

    scored, pipeline_stats = _gate_and_score_jobs(
        all_jobs,
        keywords=keyword_list,
        context=context,
        seniority=seniority,
        salary_filter=salary_filter,
        search_mode=search_mode,
    )

    if len(scored) < MIN_RESULTS_BEFORE_FALLBACK:
        tried_fallbacks: set[str] = {kw.lower() for kw in keyword_list}
        for primary in keyword_list:
            primary_intent = detect_query_intent(primary)
            for fallback_keyword in get_fallback_keywords(primary, primary_intent):
                fallback_key = fallback_keyword.lower()
                if fallback_key in tried_fallbacks:
                    continue
                tried_fallbacks.add(fallback_key)
                extra_jobs, extra_sources, extra_outcomes = _fetch_all_sources(
                    source_keys,
                    fallback_keyword,
                    location_slug=context.location_slug,
                )
                fetch_outcomes.extend(extra_outcomes)
                for name in extra_sources:
                    if name not in sources_used:
                        sources_used.append(name)
                all_jobs.extend(extra_jobs)
                extra_scored, extra_stats = _gate_and_score_jobs(
                    extra_jobs,
                    keywords=keyword_list,
                    context=context,
                    seniority=seniority,
                    salary_filter=salary_filter,
                    search_mode=search_mode,
                )
                scored.extend(extra_scored)
                pipeline_stats = pipeline_stats.merge(extra_stats)
                if len(scored) >= MIN_RESULTS_BEFORE_FALLBACK:
                    break
            if len(scored) >= MIN_RESULTS_BEFORE_FALLBACK:
                break

    gated_jobs = [job for _, job, _ in scored]
    country_counts = build_country_distribution(gated_jobs)
    slovakia_previews = top_slovakia_jobs_before_ranking(scored, limit=10)

    deduped = _deduplicate(scored)
    top = deduped[:MAX_RESULTS]

    pipeline_stats.raw_jobs_fetched = len(all_jobs)
    pipeline_stats.passed_gate = len(scored)
    pipeline_stats.removed_as_duplicates = max(0, len(scored) - len(deduped))
    pipeline_stats.results_shown = len(top)

    source_errors, provider_stats = aggregate_fetch_outcomes(fetch_outcomes)
    provider_country_diag = build_provider_country_diagnostics(fetch_outcomes)
    profesia_diag = _collect_profesia_diagnostics(fetch_outcomes)
    apply_profesia_parsed_counts(provider_stats, fetch_outcomes)
    apply_pipeline_counts(
        provider_stats,
        after_filtering=count_jobs_by_source([job for _, job, _ in scored]),
        after_dedup=count_jobs_by_source([job for _, job, _ in deduped]),
        results_shown=count_jobs_by_source([job for _, job, _ in top]),
    )
    internal_diagnostics = build_search_diagnostics(
        providers_active=len(source_keys),
        stats=provider_stats,
        raw_jobs_fetched=len(all_jobs),
        jobs_after_filtering=len(scored),
        jobs_after_dedupe=len(deduped),
        results_shown=len(top),
        total_jobs_found=len(scored),
        country_distribution=country_counts.as_dict(),
        slovakia_jobs_found_before_ranking=country_counts.slovakia,
        top_slovakia_before_ranking=slovakia_previews,
        provider_country_diagnostics=provider_country_diag,
        profesia_diagnostics=profesia_diag,
        pipeline_filter_stats=pipeline_stats,
    )

    results = [
        _to_result(
            job,
            assessment,
            search_mode=search_mode,
            priority_country=context.priority_country,
        )
        for _, job, assessment in top
    ]
    relevance_by_url = {job.url: score for score, job, _ in top}

    return JobSearchResponse(
        results=results,
        total=len(results),
        sources_used=sources_used,
        source_errors=source_errors,
        filters=JobSearchFilters(
            keyword=keyword_list[0],
            keywords=keyword_list,
            region=context.region,
            work_mode=context.work_mode,
            seniority=seniority,
            sources=source_keys,
            search_mode=search_mode,
            source_preset=source_preset,
            min_salary=min_salary,
            salary_currency=salary_currency,
            salary_period=salary_period,
            include_unknown_salary=include_unknown_salary,
            target_country=target_country or context.priority_country,
        ),
        relevance_by_url=relevance_by_url,
        diagnostics=_diagnostics_to_schema(internal_diagnostics),
    )
