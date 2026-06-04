"""
Job search and save schemas.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import Field

from app.schemas.base import CamelModel

Region = Literal["everywhere", "europe", "usa", "worldwide", "slovakia"]
WorkMode = Literal["remote", "hybrid", "onsite", "any", "unknown"]
Seniority = Literal["junior", "mid", "senior", "any", "unknown"]
JobSourceKey = Literal[
    "remotive",
    "remoteok",
    "arbeitnow",
    "jobicy",
    "profesia",
    "weworkremotely",
    "himalayas",
    "wellfound",
    "eu_startup_jobs",
    "startupjobs",
    "startup_jobs",
    "nofluffjobs",
    "justjoinit",
]
SalaryPeriod = Literal["year", "month", "hour", "unknown", "any"]
SalaryCurrency = Literal["EUR", "USD", "GBP", "any"]
TargetCountry = Literal[
    "slovakia",
    "czechia",
    "germany",
    "austria",
    "europe",
    "usa",
    "worldwide",
]
SearchMode = Literal[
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
SourcePreset = Literal["all", "remote", "europe", "startup", "slovakia", "profesia", "jobicy"]


class JobSearchFilters(CamelModel):
    keyword: str = ""
    keywords: list[str] = Field(default_factory=list)
    region: Region = "everywhere"
    work_mode: WorkMode = "any"
    seniority: Seniority = "any"
    sources: list[str] = Field(default_factory=list)
    search_mode: SearchMode = "everywhere_slovakia_priority"
    source_preset: SourcePreset = "all"
    min_salary: Optional[float] = None
    salary_currency: SalaryCurrency = "any"
    salary_period: SalaryPeriod = "any"
    include_unknown_salary: bool = True
    target_country: Optional[TargetCountry] = None


class JobSearchResult(CamelModel):
    id: str
    title: str
    company: str
    location: str
    salary: Optional[str] = None
    salary_raw: Optional[str] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    currency: Optional[str] = None
    salary_period: SalaryPeriod = "unknown"
    source: str
    url: str
    description: str
    tags: list[str] = Field(default_factory=list)
    work_mode: WorkMode = "unknown"
    region: str = "unknown"
    seniority: Seniority = "unknown"
    posted_date: Optional[str] = None
    match_score: Optional[int] = Field(default=None, ge=0, le=100)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    skills_total: Optional[int] = Field(default=None, ge=0)
    skills_matched_count: Optional[int] = Field(default=None, ge=0)
    match_explanation: Optional[str] = None
    recommendation: Optional[str] = None
    relevance_reason: Optional[str] = Field(
        default=None,
        description="Debug: why this job passed relevance (development only)",
    )
    inferred_country: Optional[str] = None
    country_rank: Optional[int] = Field(default=None, ge=1, le=20)
    country_reason: Optional[str] = None
    is_remote_compatible: Optional[bool] = None
    country_score_bonus: Optional[int] = None


class PipelineFilterStats(CamelModel):
    raw_jobs_fetched: int = 0
    removed_country_search_mode: int = 0
    removed_relevance: int = 0
    removed_as_duplicates: int = 0
    results_shown: int = 0
    removed_irrelevant_role: int = 0
    removed_salary: int = 0
    passed_gate: int = 0


class ProviderStat(CamelModel):
    fetched: int = 0
    parsed: int = 0
    after_filtering: int = 0
    after_dedup: int = 0
    results_shown: int = 0
    status: str = "empty"
    message: str | None = None


class CountryDistribution(CamelModel):
    slovakia: int = 0
    czechia: int = 0
    poland: int = 0
    germany: int = 0
    remote_worldwide: int = 0
    unknown: int = 0


class ProviderCountryDiagnostics(CamelModel):
    provider: str
    jobs_fetched: int = 0
    slovakia: int = 0
    czechia: int = 0
    poland: int = 0
    remote_worldwide: int = 0


class ProfesiaRequestDiagnostics(CamelModel):
    request_url: str
    http_status: Optional[int] = None
    raw_response_bytes: int = 0
    parsed_jobs_count: int = 0
    sample_titles: list[str] = Field(default_factory=list)
    sample_locations: list[str] = Field(default_factory=list)
    error: Optional[str] = None
    search_term: Optional[str] = None


class ProfesiaFetchDiagnostics(CamelModel):
    keywords_tried: list[str] = Field(default_factory=list)
    requests: list[ProfesiaRequestDiagnostics] = Field(default_factory=list)
    total_parsed_unique: int = 0
    status: str = "empty"
    error_summary: Optional[str] = None


class CountryDiagnosticJob(CamelModel):
    title: str
    company: str
    location: str
    url: str
    relevance_score: int = Field(ge=0, le=100)
    country_reason: Optional[str] = None


class SearchDiagnostics(CamelModel):
    providers_active: int = 0
    providers_returned_jobs: int = 0
    raw_jobs_fetched: int = 0
    jobs_after_filtering: int = 0
    jobs_after_dedupe: int = 0
    results_shown: int = 0
    total_jobs_found: int = 0
    country_distribution: CountryDistribution = Field(default_factory=CountryDistribution)
    slovakia_jobs_found_before_ranking: int = 0
    top_slovakia_before_ranking: list[CountryDiagnosticJob] = Field(default_factory=list)
    provider_country_diagnostics: list[ProviderCountryDiagnostics] = Field(
        default_factory=list
    )
    profesia_diagnostics: Optional[ProfesiaFetchDiagnostics] = None
    pipeline_filter_stats: PipelineFilterStats = Field(
        default_factory=PipelineFilterStats
    )
    provider_stats: dict[str, ProviderStat] = Field(default_factory=dict)
    provider_health: dict[str, str] = Field(default_factory=dict)


class JobSearchResponse(CamelModel):
    results: list[JobSearchResult]
    total: int
    sources_used: list[str] = Field(default_factory=list)
    source_errors: list[str] = Field(default_factory=list)
    filters: JobSearchFilters
    relevance_by_url: dict[str, int] = Field(default_factory=dict, exclude=True)
    diagnostics: SearchDiagnostics | None = None


class JobSaveRequest(CamelModel):
    title: str = Field(min_length=1, max_length=200)
    company: str = Field(min_length=1, max_length=200)
    location: str = Field(min_length=1, max_length=200)
    salary: Optional[str] = Field(default=None, max_length=100)
    source: Optional[str] = Field(default=None, max_length=100)
    url: str = Field(min_length=1, max_length=2000)
    description: Optional[str] = Field(default=None, max_length=10000)
    match_score: Optional[int] = Field(default=None, ge=0, le=100)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    recommendation: Optional[str] = None
