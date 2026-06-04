"""Wellfound (AngelList) best-effort provider.

Wellfound does not expose a stable public jobs API for server-side clients.
This provider attempts a legacy search endpoint and returns an empty list when
blocked by bot protection instead of failing the global search.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse

from app.services.job_providers.base import JobProvider, NormalizedJob
from app.services.job_providers.http_client import fetch_text, is_blocked_html
from app.services.job_providers.inference import infer_region, infer_seniority, short_description
from app.services.job_providers.keyword_filter import matches_keyword
from app.services.job_providers.text_cleanup import clean_html_text
from app.services.salary_normalizer import enrich_job_salary

WELLFOUND_SEARCH_URL = "https://wellfound.com/role/l/{slug}"


def parse_wellfound_payload(payload: object) -> list[NormalizedJob]:
    if not isinstance(payload, dict):
        return []
    jobs_raw = payload.get("jobs") or payload.get("results") or payload.get("data")
    if not isinstance(jobs_raw, list):
        return []

    results: list[NormalizedJob] = []
    for raw in jobs_raw:
        if not isinstance(raw, dict):
            continue
        title = clean_html_text(str(raw.get("title") or raw.get("name") or ""))
        company_obj = raw.get("company") if isinstance(raw.get("company"), dict) else {}
        company = clean_html_text(str(company_obj.get("name") or raw.get("company_name") or ""))
        url = str(raw.get("url") or raw.get("absolute_url") or raw.get("apply_url") or "").strip()
        if not (title and company and url):
            continue
        location = clean_html_text(str(raw.get("location") or raw.get("location_tag") or "Remote"))
        description = short_description(clean_html_text(str(raw.get("description") or title)))
        tags = [str(raw.get("role") or "startup")]
        haystack = f"{title} {description} {location}"
        job = NormalizedJob(
            id=f"wellfound:{raw.get('id') or url}",
            title=title,
            company=company,
            location=location,
            salary=clean_html_text(str(raw.get("compensation") or raw.get("salary") or "")) or None,
            source="Wellfound",
            url=url,
            description=description,
            tags=tags,
            work_mode="remote" if "remote" in location.lower() else "unknown",
            region=infer_region(location, haystack),
            seniority=infer_seniority(title, haystack),
        )
        results.append(enrich_job_salary(job))
    return results


class WellfoundProvider(JobProvider):
    name = "Wellfound"
    source_key = "wellfound"

    def fetch_jobs(
        self,
        *,
        keyword: str | None = None,
        limit: int = 100,
        location_slug: str | None = None,
    ) -> list[NormalizedJob]:
        _ = location_slug
        slug = "software-engineer"
        if keyword and keyword.strip():
            slug = keyword.strip().lower().replace(" ", "-")
        url = WELLFOUND_SEARCH_URL.format(slug=urllib.parse.quote(slug))
        try:
            text = fetch_text(url)
        except urllib.error.HTTPError as exc:
            if exc.code in {401, 403}:
                self._set_fetch_status("blocked", "403")
            else:
                self._set_fetch_status("http_error", str(exc.code))
            return []
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            self._set_fetch_status("error", str(exc))
            return []

        if is_blocked_html(text):
            self._set_fetch_status("blocked", "blocked")
            return []

        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return []

        jobs = parse_wellfound_payload(payload)
        if keyword and keyword.strip():
            jobs = [
                job
                for job in jobs
                if matches_keyword(
                    f"{job.title} {job.description} {' '.join(job.tags)}",
                    keyword,
                )
            ]
        if jobs:
            self._set_fetch_status("success")
        else:
            self._set_fetch_status("empty")
        return jobs[:limit]
