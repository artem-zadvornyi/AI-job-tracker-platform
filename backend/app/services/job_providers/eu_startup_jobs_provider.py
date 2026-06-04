"""EU Startup Jobs provider — auto-disables when the API is unavailable."""

from __future__ import annotations

import json

from app.services.job_providers.base import JobProvider, NormalizedJob
from app.services.job_providers.http_client import fetch_http, is_blocked_html
from app.services.job_providers.inference import infer_region, infer_seniority, short_description
from app.services.job_providers.keyword_filter import matches_keyword
from app.services.job_providers.text_cleanup import clean_html_text
from app.services.salary_normalizer import enrich_job_salary

# Known endpoints — WP Job Manager post type is not exposed publicly (404).
EU_STARTUP_JOBS_ENDPOINTS = (
    "https://www.eu-startups.com/wp-json/wp/v2/job_listing?per_page=50",
    "https://www.eu-startups.com/wp-json/wp/v2/posts?categories=jobs&per_page=50",
)

_PROVIDER_DISABLED = False
_DISABLE_REASON: str | None = None


def is_eu_startup_jobs_disabled() -> bool:
    return _PROVIDER_DISABLED


def eu_startup_jobs_disable_reason() -> str | None:
    return _DISABLE_REASON


def _disable_provider(reason: str) -> None:
    global _PROVIDER_DISABLED, _DISABLE_REASON
    _PROVIDER_DISABLED = True
    _DISABLE_REASON = reason


def parse_eu_startup_jobs_payload(payload: object) -> list[NormalizedJob]:
    if not isinstance(payload, list):
        return []

    results: list[NormalizedJob] = []
    for raw in payload:
        if not isinstance(raw, dict):
            continue
        title_raw = raw.get("title")
        if isinstance(title_raw, dict):
            title = clean_html_text(str(title_raw.get("rendered") or ""))
        else:
            title = clean_html_text(str(title_raw or ""))
        link = str(raw.get("link") or "").strip()
        if not (title and link):
            continue
        content = raw.get("content")
        description_html = ""
        if isinstance(content, dict):
            description_html = clean_html_text(str(content.get("rendered") or ""))
        description = short_description(description_html or title)
        meta = raw.get("meta") if isinstance(raw.get("meta"), dict) else {}
        company = clean_html_text(str(meta.get("_company_name") or meta.get("company") or "Startup"))
        location = clean_html_text(str(meta.get("_job_location") or meta.get("location") or "Europe"))
        haystack = f"{title} {description} {location}"

        job = NormalizedJob(
            id=f"eu_startup_jobs:{raw.get('id') or link}",
            title=title,
            company=company,
            location=location,
            salary=None,
            source="EU Startup Jobs",
            url=link,
            description=description,
            tags=["startup", "europe"],
            work_mode="remote" if "remote" in haystack.lower() else "unknown",
            region=infer_region(location, haystack),
            seniority=infer_seniority(title, haystack),
            posted_date=str(raw.get("date") or "") or None,
        )
        results.append(enrich_job_salary(job))
    return results


class EUStartupJobsProvider(JobProvider):
    name = "EU Startup Jobs"
    source_key = "eu_startup_jobs"

    def fetch_jobs(
        self,
        *,
        keyword: str | None = None,
        limit: int = 100,
        location_slug: str | None = None,
    ) -> list[NormalizedJob]:
        _ = location_slug
        if _PROVIDER_DISABLED:
            self._set_fetch_status("disabled", _DISABLE_REASON)
            return []

        for endpoint in EU_STARTUP_JOBS_ENDPOINTS:
            response = fetch_http(endpoint)
            if response.status == 404:
                continue
            if response.status >= 400:
                _disable_provider(f"HTTP {response.status}")
                self._set_fetch_status("http_error", f"HTTP {response.status}")
                return []
            if is_blocked_html(response.body):
                self._set_fetch_status("blocked", "blocked")
                return []

            try:
                payload = json.loads(response.body)
            except json.JSONDecodeError:
                continue

            jobs = parse_eu_startup_jobs_payload(payload)
            if keyword and keyword.strip():
                jobs = [
                    job
                    for job in jobs
                    if matches_keyword(
                        f"{job.title} {job.description} {job.company}",
                        keyword,
                    )
                ]
            if jobs:
                self._set_fetch_status("success")
                return jobs[:limit]

        _disable_provider("endpoint unavailable (404)")
        self._set_fetch_status("http_error", "404")
        return []
