"""Himalayas public remote jobs API provider."""

from __future__ import annotations

import urllib.error
import urllib.parse

from app.services.job_providers.base import JobProvider, NormalizedJob
from app.services.job_providers.http_client import fetch_json, provider_error
from app.services.job_providers.inference import infer_region, infer_seniority, short_description
from app.services.job_providers.text_cleanup import clean_html_text
from app.services.job_display import format_posted_date
from app.services.salary_normalizer import build_parsed_salary, enrich_job_salary, format_salary_display

HIMALAYAS_SEARCH_URL = "https://himalayas.app/jobs/api/search"


def _location_text(raw: dict) -> str:
    restrictions = raw.get("locationRestrictions") or []
    if isinstance(restrictions, list) and restrictions:
        parts: list[str] = []
        for item in restrictions[:3]:
            if isinstance(item, dict):
                parts.append(str(item.get("name") or item.get("country") or ""))
            else:
                parts.append(str(item))
        joined = ", ".join(part for part in parts if part)
        if joined:
            return joined
    return "Remote · Worldwide"


def _format_himalayas_salary(raw: dict) -> str | None:
    parsed = build_parsed_salary(
        salary_min=raw.get("minSalary"),
        salary_max=raw.get("maxSalary"),
        currency=str(raw.get("currency") or "") or None,
        salary_period="year",
    )
    return format_salary_display(parsed)


def parse_himalayas_payload(payload: object) -> list[NormalizedJob]:
    if not isinstance(payload, dict):
        return []
    jobs_raw = payload.get("jobs")
    if not isinstance(jobs_raw, list):
        return []

    results: list[NormalizedJob] = []
    for raw in jobs_raw:
        if not isinstance(raw, dict):
            continue
        title = clean_html_text(str(raw.get("title") or ""))
        company = clean_html_text(str(raw.get("companyName") or ""))
        url = str(raw.get("applicationLink") or raw.get("guid") or "").strip()
        if not (title and company and url):
            continue

        excerpt = clean_html_text(str(raw.get("excerpt") or ""))
        description_html = clean_html_text(str(raw.get("description") or ""))
        description = short_description(excerpt or description_html or title)
        location = _location_text(raw)
        categories = raw.get("categories") or raw.get("parentCategories") or []
        tags = [str(tag) for tag in categories[:8] if str(tag).strip()]
        haystack = f"{title} {description} {' '.join(tags)} {location}"

        salary_text = _format_himalayas_salary(raw)
        job = NormalizedJob(
            id=f"himalayas:{raw.get('guid') or url}",
            title=title,
            company=company,
            location=location,
            salary=salary_text,
            source="Himalayas",
            url=url,
            description=description,
            tags=tags,
            work_mode="remote",
            region=infer_region(location, haystack),
            seniority=infer_seniority(title, haystack),
            posted_date=format_posted_date(raw.get("pubDate")),
            salary_raw=salary_text,
            salary_min=raw.get("minSalary"),
            salary_max=raw.get("maxSalary"),
            currency=str(raw.get("currency") or "") or None,
            salary_period="year" if raw.get("minSalary") or raw.get("maxSalary") else "unknown",
        )
        results.append(enrich_job_salary(job))
    return results


class HimalayasProvider(JobProvider):
    name = "Himalayas"
    source_key = "himalayas"

    def fetch_jobs(
        self,
        *,
        keyword: str | None = None,
        limit: int = 100,
        location_slug: str | None = None,
    ) -> list[NormalizedJob]:
        _ = location_slug
        params: dict[str, str] = {"page": "1"}
        if keyword and keyword.strip():
            params["q"] = keyword.strip()
        url = f"{HIMALAYAS_SEARCH_URL}?{urllib.parse.urlencode(params)}"
        try:
            payload = fetch_json(url)
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            raise provider_error(self.name, exc) from exc
        return parse_himalayas_payload(payload)[:limit]
