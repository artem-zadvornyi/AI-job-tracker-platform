"""StartupJobs.cz public search API provider."""

from __future__ import annotations

import urllib.error
import urllib.parse

from app.services.job_providers.base import JobProvider, NormalizedJob
from app.services.job_providers.http_client import fetch_json, provider_error
from app.services.job_providers.inference import infer_region, infer_seniority, short_description
from app.services.job_providers.keyword_filter import matches_keyword
from app.services.job_providers.text_cleanup import clean_html_text
from app.services.salary_normalizer import enrich_job_salary

STARTUPJOBS_API_URL = "https://core.startupjobs.cz/api/search/offers"
STARTUPJOBS_BASE_URL = "https://www.startupjobs.cz/nabidka"


def _localized_text(value: object) -> str:
    if isinstance(value, dict):
        for key in ("en", "cs"):
            text = value.get(key)
            if isinstance(text, str) and text.strip():
                return clean_html_text(text)
        for text in value.values():
            if isinstance(text, str) and text.strip():
                return clean_html_text(text)
    return clean_html_text(str(value or ""))


def _location_text(raw: dict) -> str:
    locations = raw.get("locations") or []
    if isinstance(locations, list) and locations:
        first = locations[0]
        if isinstance(first, dict):
            name = first.get("name")
            if isinstance(name, dict):
                localized = _localized_text(name)
                if localized:
                    return localized
    prefs = raw.get("locationPreference") or []
    if isinstance(prefs, list) and "remote" in prefs:
        return "Remote · Europe"
    return "Europe"


def _salary_text(raw: dict) -> tuple[str | None, float | None, float | None, str | None]:
    salary = raw.get("salary")
    if not isinstance(salary, dict):
        return None, None, None, None
    minimum = salary.get("minimum") if isinstance(salary.get("minimum"), dict) else {}
    maximum = salary.get("maximum") if isinstance(salary.get("maximum"), dict) else {}
    salary_min = float(minimum.get("amount")) if minimum.get("amount") else None
    salary_max = float(maximum.get("amount")) if maximum.get("amount") else None
    currency = str(minimum.get("currency") or maximum.get("currency") or "")
    unit = str(salary.get("unit") or "month")
    if salary_min and salary_max:
        text = f"{salary_min:g}-{salary_max:g} {currency}/{unit}"
    elif salary_min:
        text = f"from {salary_min:g} {currency}/{unit}"
    elif salary_max:
        text = f"up to {salary_max:g} {currency}/{unit}"
    else:
        text = None
    return text, salary_min, salary_max, currency or None


def parse_startupjobs_payload(payload: object) -> list[NormalizedJob]:
    if not isinstance(payload, dict):
        return []
    members = payload.get("member")
    if not isinstance(members, list):
        return []

    results: list[NormalizedJob] = []
    for raw in members:
        if not isinstance(raw, dict):
            continue
        title = _localized_text(raw.get("title"))
        company_obj = raw.get("company") if isinstance(raw.get("company"), dict) else {}
        company = clean_html_text(str(company_obj.get("name") or ""))
        slug = str(raw.get("slug") or raw.get("id") or "").strip()
        if not (title and company and slug):
            continue
        url = f"{STARTUPJOBS_BASE_URL}/{slug}"
        description = _localized_text(raw.get("description"))
        location = _location_text(raw)
        skills = raw.get("skills") or []
        tags = [
            str(skill.get("name"))
            for skill in skills
            if isinstance(skill, dict) and str(skill.get("name") or "").strip()
        ][:10]
        haystack = f"{title} {description} {' '.join(tags)} {location}"
        salary_text, salary_min, salary_max, currency = _salary_text(raw)
        prefs = raw.get("locationPreference") or []
        work_mode = "remote" if isinstance(prefs, list) and "remote" in prefs else "hybrid"

        job = NormalizedJob(
            id=f"startupjobs:{raw.get('id') or slug}",
            title=title,
            company=company,
            location=location,
            salary=salary_text,
            source="Startup Jobs",
            url=url,
            description=short_description(description or title),
            tags=tags,
            work_mode=work_mode,
            region=infer_region(location, haystack),
            seniority=infer_seniority(title, haystack),
            salary_raw=salary_text,
            salary_min=salary_min,
            salary_max=salary_max,
            currency=currency,
            salary_period="month" if salary_text else "unknown",
        )
        results.append(enrich_job_salary(job))
    return results


class StartupJobsProvider(JobProvider):
    name = "Startup Jobs"
    source_key = "startupjobs"

    def fetch_jobs(
        self,
        *,
        keyword: str | None = None,
        limit: int = 100,
        location_slug: str | None = None,
    ) -> list[NormalizedJob]:
        _ = location_slug
        page_size = min(max(limit, 1), 100)
        query = urllib.parse.urlencode({"page": "1", "limit": str(page_size)})
        url = f"{STARTUPJOBS_API_URL}?{query}"
        try:
            payload = fetch_json(url)
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            raise provider_error(self.name, exc) from exc

        jobs = parse_startupjobs_payload(payload)
        if keyword and keyword.strip():
            jobs = [
                job
                for job in jobs
                if matches_keyword(
                    f"{job.title} {job.description} {' '.join(job.tags)}",
                    keyword,
                )
            ]
        return jobs[:limit]
