"""NoFluffJobs public search API provider."""

from __future__ import annotations

import urllib.error
import urllib.parse

from app.services.job_providers.base import JobProvider, NormalizedJob
from app.services.job_providers.http_client import post_json, provider_error
from app.services.job_providers.inference import infer_region, infer_seniority, short_description
from app.services.job_providers.text_cleanup import clean_html_text
from app.services.salary_normalizer import (
    enrich_job_salary,
    format_salary_display,
    parse_period_from_salary_dict,
    build_parsed_salary,
)

NOFLUFFJOBS_SEARCH_URL = "https://nofluffjobs.com/api/search/posting"


def _location_from_posting(raw: dict) -> str:
    location = raw.get("location") or {}
    if isinstance(location, dict):
        places = location.get("places") or []
        if places and isinstance(places[0], dict):
            city = str(places[0].get("city") or "").strip()
            if city:
                return city
    return str(raw.get("fullyRemote") and "Remote" or "Poland")


def _salary_fields(raw: dict) -> tuple[str | None, float | None, float | None, str | None, str]:
    salary = raw.get("salary")
    if not isinstance(salary, dict):
        return None, None, None, None, "unknown"

    salary_from = salary.get("from")
    salary_to = salary.get("to")
    currency = str(salary.get("currency") or "PLN").strip() or "PLN"
    period = parse_period_from_salary_dict(salary)

    parsed = build_parsed_salary(
        salary_min=float(salary_from) if salary_from is not None else None,
        salary_max=float(salary_to) if salary_to is not None else None,
        currency=currency,
        salary_period=period,
    )
    display = format_salary_display(parsed)

    if not display and (salary_from or salary_to):
        parts: list[str] = []
        if salary_from and salary_to:
            parts.append(f"{salary_from:g}–{salary_to:g} {currency}")
        elif salary_from:
            parts.append(f"from {salary_from:g} {currency}")
        elif salary_to:
            parts.append(f"up to {salary_to:g} {currency}")
        display = " · ".join(parts) + " · period unknown"

    return (
        display,
        parsed.salary_min,
        parsed.salary_max,
        parsed.currency,
        parsed.salary_period,
    )


def parse_nofluffjobs_payload(payload: object) -> list[NormalizedJob]:
    if not isinstance(payload, dict):
        return []
    postings = payload.get("postings")
    if not isinstance(postings, list):
        return []

    results: list[NormalizedJob] = []
    for raw in postings:
        if not isinstance(raw, dict):
            continue
        title = clean_html_text(str(raw.get("title") or ""))
        company = clean_html_text(str(raw.get("name") or ""))
        slug = str(raw.get("url") or raw.get("id") or "").strip()
        if not (title and company and slug):
            continue
        url = f"https://nofluffjobs.com/job/{slug.strip('/')}"
        requirements = raw.get("requirements") or raw.get("technology") or []
        tags = [str(tag) for tag in requirements[:10] if str(tag).strip()]
        location = _location_from_posting(raw)
        haystack = f"{title} {' '.join(tags)} {location} Poland Europe"
        salary_text, salary_min, salary_max, currency, salary_period = _salary_fields(raw)

        job = NormalizedJob(
            id=f"nofluffjobs:{raw.get('id') or slug}",
            title=title,
            company=company,
            location=location,
            salary=salary_text,
            source="NoFluffJobs",
            url=url,
            description=short_description(f"{title}. Skills: {', '.join(tags)}"),
            tags=tags,
            work_mode="remote" if raw.get("fullyRemote") else "hybrid",
            region=infer_region(location, haystack),
            seniority=infer_seniority(title, haystack),
            salary_raw=salary_text,
            salary_min=salary_min,
            salary_max=salary_max,
            currency=currency,
            salary_period=salary_period,
        )
        results.append(enrich_job_salary(job))
    return results


class NoFluffJobsProvider(JobProvider):
    name = "NoFluffJobs"
    source_key = "nofluffjobs"

    def fetch_jobs(
        self,
        *,
        keyword: str | None = None,
        limit: int = 100,
        location_slug: str | None = None,
    ) -> list[NormalizedJob]:
        _ = location_slug
        requirement = []
        if keyword and keyword.strip():
            requirement = [part.strip() for part in keyword.split() if part.strip()][:3]

        query = urllib.parse.urlencode(
            {
                "limit": str(min(max(limit, 1), 100)),
                "offset": "0",
                "withSalary": "true",
                "salaryCurrency": "PLN",
                "salaryPeriod": "month",
                "region": "pl",
            }
        )
        url = f"{NOFLUFFJOBS_SEARCH_URL}?{query}"
        body = {"page": 1, "criteriaSearch": {"requirement": requirement}}
        try:
            payload = post_json(url, body)
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            raise provider_error(self.name, exc) from exc
        return parse_nofluffjobs_payload(payload)[:limit]
