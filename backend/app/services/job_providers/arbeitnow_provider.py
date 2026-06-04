"""
Arbeitnow public job board API provider.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from app.services.job_providers.base import JobProvider, NormalizedJob
from app.services.job_providers.inference import (
    infer_region,
    infer_seniority,
    infer_work_mode,
    short_description,
)
from app.services.job_providers.text_cleanup import clean_html_text

ARBEITNOW_API_URL = "https://www.arbeitnow.com/api/job-board-api"
USER_AGENT = "AI-Job-Tracker/1.0"


class ArbeitnowProvider(JobProvider):
    name = "Arbeitnow"
    source_key = "arbeitnow"

    def fetch_jobs(
        self,
        *,
        keyword: str | None = None,
        limit: int = 100,
        location_slug: str | None = None,
    ) -> list[NormalizedJob]:
        _ = location_slug
        request = urllib.request.Request(
            ARBEITNOW_API_URL,
            headers={"User-Agent": USER_AGENT},
        )
        with urllib.request.urlopen(request, timeout=12) as response:
            payload = json.loads(response.read().decode("utf-8"))

        raw_jobs: list[dict] = []
        if isinstance(payload, dict):
            data = payload.get("data")
            if isinstance(data, list):
                raw_jobs = [item for item in data if isinstance(item, dict)]
        elif isinstance(payload, list):
            raw_jobs = [item for item in payload if isinstance(item, dict)]

        if not raw_jobs:
            raise ValueError("Unexpected Arbeitnow API response")

        results: list[NormalizedJob] = []
        for raw in raw_jobs:
            title = str(raw.get("title") or "").strip()
            company = str(raw.get("company_name") or raw.get("company") or "").strip()
            slug = str(raw.get("slug") or raw.get("id") or "").strip()
            url = str(raw.get("url") or "").strip()
            if not url and slug:
                url = f"https://www.arbeitnow.com/jobs/companies/{slug}"
            if not (title and company and url):
                continue

            job_id = slug or url
            location = str(raw.get("location") or "Remote").strip()
            if raw.get("remote") is True:
                location = f"{location} · Remote".strip(" ·")

            description = clean_html_text(str(raw.get("description") or ""))
            tags = [
                str(tag).strip()
                for tag in (raw.get("tags") or [])
                if str(tag).strip()
            ]
            haystack = f"{title} {description} {' '.join(tags)} {location}"

            if keyword and keyword.strip():
                needle = keyword.strip().lower()
                haystack = f"{title} {description} {' '.join(tags)}".lower()
                if needle not in haystack and not any(
                    token in haystack
                    for token in re.split(r"\W+", needle)
                    if len(token) > 2
                ):
                    continue

            results.append(
                NormalizedJob(
                    id=f"arbeitnow:{job_id}",
                    title=title,
                    company=company,
                    location=location,
                    salary=None,
                    source=self.name,
                    url=url,
                    description=short_description(description),
                    tags=tags[:12],
                    work_mode=(
                        "remote"
                        if raw.get("remote") is True
                        else infer_work_mode(haystack)
                    ),
                    region=infer_region(location, haystack),
                    seniority=infer_seniority(title, haystack),
                )
            )
        return results[:limit]
