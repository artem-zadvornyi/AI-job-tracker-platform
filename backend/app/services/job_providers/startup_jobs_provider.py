"""Startup.jobs provider (best-effort; often blocked by Cloudflare).

Attempts the public site search page and returns an empty list when blocked.
"""

from __future__ import annotations

import re
import urllib.error
import urllib.parse

from app.services.job_providers.base import JobProvider, NormalizedJob
from app.services.job_providers.http_client import fetch_text, is_blocked_html
from app.services.job_providers.inference import infer_region, infer_seniority, short_description
from app.services.job_providers.text_cleanup import clean_html_text
from app.services.salary_normalizer import enrich_job_salary

STARTUP_JOBS_SEARCH_URL = "https://startup.jobs/search"


def parse_startup_jobs_html(html: str) -> list[NormalizedJob]:
    pattern = re.compile(
        r'href="(?P<url>/[^"]+/jobs/\d+[^"]*)"[^>]*>\s*(?P<title>[^<]+)\s*</a>',
        re.IGNORECASE,
    )
    company_pattern = re.compile(
        r'class="[^"]*company[^"]*"[^>]*>\s*(?P<company>[^<]+)',
        re.IGNORECASE,
    )

    results: list[NormalizedJob] = []
    seen: set[str] = set()
    for match in pattern.finditer(html):
        url_path = match.group("url")
        title = clean_html_text(match.group("title"))
        if not title:
            continue
        url = f"https://startup.jobs{url_path}" if url_path.startswith("/") else url_path
        if url in seen:
            continue
        seen.add(url)
        company_match = company_pattern.search(html[match.start() : match.start() + 500])
        company = clean_html_text(company_match.group("company")) if company_match else "Startup"
        location = "Remote · Worldwide"
        haystack = f"{title} {company} {location}"
        job = NormalizedJob(
            id=f"startup_jobs:{url.rstrip('/').split('/')[-1]}",
            title=title,
            company=company,
            location=location,
            salary=None,
            source="Startup.jobs",
            url=url,
            description=short_description(f"{title} at {company}"),
            tags=["startup"],
            work_mode="remote",
            region=infer_region(location, haystack),
            seniority=infer_seniority(title, haystack),
        )
        results.append(enrich_job_salary(job))
    return results


class StartupJobsBoardProvider(JobProvider):
    """startup.jobs board (distinct from StartupJobs.cz)."""

    name = "Startup.jobs"
    source_key = "startup_jobs"

    def fetch_jobs(
        self,
        *,
        keyword: str | None = None,
        limit: int = 100,
        location_slug: str | None = None,
    ) -> list[NormalizedJob]:
        _ = location_slug
        params = {}
        if keyword and keyword.strip():
            params["q"] = keyword.strip()
        url = STARTUP_JOBS_SEARCH_URL
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        try:
            html = fetch_text(url)
        except urllib.error.HTTPError as exc:
            if exc.code in {401, 403}:
                self._set_fetch_status("blocked", "403")
            else:
                self._set_fetch_status("http_error", str(exc.code))
            return []
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            self._set_fetch_status("error", str(exc))
            return []

        if is_blocked_html(html):
            self._set_fetch_status("blocked", "blocked")
            return []

        jobs = parse_startup_jobs_html(html)[:limit]
        self._set_fetch_status("success" if jobs else "empty")
        return jobs
