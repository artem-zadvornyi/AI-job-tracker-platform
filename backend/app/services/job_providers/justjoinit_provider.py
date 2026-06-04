"""JustJoinIT public offers API provider."""

from __future__ import annotations

import urllib.error
import urllib.parse

from app.services.job_providers.base import JobProvider, NormalizedJob
from app.services.job_providers.http_client import fetch_json, provider_error
from app.services.job_providers.inference import infer_region, infer_seniority, short_description
from app.services.job_providers.keyword_filter import matches_keyword
from app.services.job_providers.text_cleanup import clean_html_text
from app.services.salary_normalizer import enrich_job_salary, parse_period_token

JUSTJOINIT_API_URL = "https://api.justjoin.it/v2/user-panel/offers/by-cursor"


def _salary_text(
    employment_types: list[dict],
) -> tuple[str | None, float | None, float | None, str | None, str]:
    for item in employment_types:
        if not isinstance(item, dict):
            continue
        currency = str(item.get("currency") or "").upper()
        period = parse_period_token(str(item.get("unit") or ""))
        salary_from = item.get("from")
        salary_to = item.get("to")
        if salary_from or salary_to:
            period_label = f"/{period}" if period != "unknown" else ""
            if salary_from and salary_to:
                text = f"{salary_from:g}-{salary_to:g} {currency}{period_label}".strip()
            elif salary_from:
                text = f"from {salary_from:g} {currency}{period_label}".strip()
            else:
                text = f"up to {salary_to:g} {currency}{period_label}".strip()
            return text, salary_from, salary_to, currency or None, period
    return None, None, None, None, "unknown"


def parse_justjoinit_payload(payload: object) -> list[NormalizedJob]:
    if not isinstance(payload, dict):
        return []
    offers = payload.get("data")
    if not isinstance(offers, list):
        return []

    results: list[NormalizedJob] = []
    for raw in offers:
        if not isinstance(raw, dict):
            continue
        title = clean_html_text(str(raw.get("title") or ""))
        company = clean_html_text(str(raw.get("companyName") or ""))
        slug = str(raw.get("slug") or "").strip()
        if not (title and company and slug):
            continue
        url = f"https://justjoin.it/job-offer/{slug}"
        city = clean_html_text(str(raw.get("city") or "Poland"))
        workplace = str(raw.get("workplaceType") or "unknown")
        skills = raw.get("requiredSkills") or raw.get("niceToHaveSkills") or []
        tags = [str(skill) for skill in skills[:8] if str(skill).strip()]
        haystack = f"{title} {company} {city} {' '.join(tags)}"
        employment_types = raw.get("employmentTypes") or []
        salary_text, salary_min, salary_max, currency, salary_period = _salary_text(
            employment_types if isinstance(employment_types, list) else []
        )

        job = NormalizedJob(
            id=f"justjoinit:{raw.get('guid') or slug}",
            title=title,
            company=company,
            location=city,
            salary=salary_text,
            source="JustJoinIT",
            url=url,
            description=short_description(f"{title} at {company}. {workplace} role."),
            tags=tags,
            work_mode=workplace if workplace in {"remote", "hybrid", "onsite"} else "unknown",
            region=infer_region(city, haystack),
            seniority=infer_seniority(title, str(raw.get("experienceLevel") or "")),
            posted_date=str(raw.get("publishedAt") or "") or None,
            salary_raw=salary_text,
            salary_min=salary_min,
            salary_max=salary_max,
            currency=currency,
            salary_period=salary_period,
        )
        results.append(enrich_job_salary(job))
    return results


class JustJoinITProvider(JobProvider):
    name = "JustJoinIT"
    source_key = "justjoinit"

    def fetch_jobs(
        self,
        *,
        keyword: str | None = None,
        limit: int = 100,
        location_slug: str | None = None,
    ) -> list[NormalizedJob]:
        _ = location_slug
        count = min(max(limit, 1), 100)
        url = f"{JUSTJOINIT_API_URL}?{urllib.parse.urlencode({'itemsCount': str(count)})}"
        try:
            payload = fetch_json(url)
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            raise provider_error(self.name, exc) from exc

        jobs = parse_justjoinit_payload(payload)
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
