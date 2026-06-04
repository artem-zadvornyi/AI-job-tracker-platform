"""
Jobicy public remote jobs API provider.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from html import unescape

from app.services.job_providers.base import JobProvider, NormalizedJob
from app.services.job_providers.inference import infer_region, infer_seniority, short_description
from app.services.job_providers.text_cleanup import clean_html_text
from app.services.salary_normalizer import build_parsed_salary, enrich_job_salary, format_salary_display

JOBICY_API_URL = "https://jobicy.com/api/v2/remote-jobs"
USER_AGENT = "AI-Job-Tracker/1.0"
REQUEST_TIMEOUT = 12
MAX_API_COUNT = 50


def _as_string_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        text = clean_html_text(unescape(value))
        return [text] if text else []
    if isinstance(value, list):
        result: list[str] = []
        for item in value:
            text = clean_html_text(unescape(str(item)))
            if text:
                result.append(text)
        return result
    text = clean_html_text(str(value))
    return [text] if text else []


def _format_salary(raw: dict) -> tuple[str | None, float | None, float | None, str | None]:
    salary_min_raw = raw.get("annualSalaryMin")
    salary_max_raw = raw.get("annualSalaryMax")
    currency = str(raw.get("salaryCurrency") or "").strip() or None

    salary_min = float(salary_min_raw) if salary_min_raw else None
    salary_max = float(salary_max_raw) if salary_max_raw else None

    parsed = build_parsed_salary(
        salary_min=salary_min,
        salary_max=salary_max,
        currency=currency,
        salary_period="year",
    )
    display = format_salary_display(parsed)
    raw_text = display
    if not raw_text and (salary_min or salary_max):
        if salary_min and salary_max:
            raw_text = f"{salary_min} – {salary_max} {currency or ''}/year".strip()
        elif salary_min:
            raw_text = f"from {salary_min} {currency or ''}/year".strip()
        elif salary_max:
            raw_text = f"up to {salary_max} {currency or ''}/year".strip()
    return raw_text, salary_min, salary_max, currency


def _normalize_job(raw: dict) -> NormalizedJob | None:
    job_id = str(raw.get("id", "")).strip()
    title = clean_html_text(str(raw.get("jobTitle") or ""))
    company = clean_html_text(str(raw.get("companyName") or ""))
    url = str(raw.get("url") or "").strip()
    if not (job_id and title and company and url):
        return None

    geo = clean_html_text(str(raw.get("jobGeo") or "Anywhere"))
    location = geo if geo else "Remote · Worldwide"

    industries = _as_string_list(raw.get("jobIndustry"))
    job_types = _as_string_list(raw.get("jobType"))
    tags = [*industries[:4], *job_types[:2], "remote", "jobicy"]

    excerpt = clean_html_text(str(raw.get("jobExcerpt") or ""))
    full_description = clean_html_text(str(raw.get("jobDescription") or ""))
    description_source = excerpt or full_description
    description = short_description(description_source or title)

    level = clean_html_text(str(raw.get("jobLevel") or ""))
    haystack = f"{title} {description} {' '.join(tags)} {level}"
    seniority = infer_seniority(title, haystack)
    if level and level.lower() != "any":
        level_lower = level.lower()
        if "senior" in level_lower:
            seniority = "senior"
        elif "junior" in level_lower or "entry" in level_lower:
            seniority = "junior"
        elif "mid" in level_lower:
            seniority = "mid"

    posted = str(raw.get("pubDate") or "").strip() or None

    salary_text, salary_min, salary_max, currency = _format_salary(raw)

    job = NormalizedJob(
        id=f"jobicy:{job_id}",
        title=title,
        company=company,
        location=location,
        salary=salary_text,
        source="Jobicy",
        url=url,
        description=description,
        tags=tags[:10],
        work_mode="remote",
        region=infer_region(location, haystack),
        seniority=seniority,
        posted_date=posted,
        salary_raw=salary_text,
        salary_min=salary_min,
        salary_max=salary_max,
        currency=currency,
        salary_period="year" if salary_min or salary_max else "unknown",
    )
    return enrich_job_salary(job)


def parse_jobicy_payload(payload: object) -> list[NormalizedJob]:
    """Parse Jobicy API JSON into normalized jobs."""
    if not isinstance(payload, dict):
        return []

    jobs_raw = payload.get("jobs")
    if not isinstance(jobs_raw, list):
        return []

    results: list[NormalizedJob] = []
    for raw in jobs_raw:
        if not isinstance(raw, dict):
            continue
        normalized = _normalize_job(raw)
        if normalized is not None:
            results.append(normalized)
    return results


class JobicyProvider(JobProvider):
    name = "Jobicy"
    source_key = "jobicy"

    def fetch_jobs(
        self,
        *,
        keyword: str | None = None,
        limit: int = 100,
        location_slug: str | None = None,
    ) -> list[NormalizedJob]:
        _ = location_slug
        count = min(max(limit, 1), MAX_API_COUNT)
        params: dict[str, str] = {"count": str(count)}
        if keyword and keyword.strip():
            params["tag"] = keyword.strip()

        query = urllib.parse.urlencode(params)
        url = f"{JOBICY_API_URL}?{query}"

        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (
            urllib.error.URLError,
            TimeoutError,
            ValueError,
            json.JSONDecodeError,
            OSError,
        ) as exc:
            raise ValueError(f"Jobicy fetch failed: {exc}") from exc

        return parse_jobicy_payload(payload)[:limit]
