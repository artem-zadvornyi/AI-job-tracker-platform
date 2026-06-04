"""
Remotive public API provider.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from app.services.job_providers.base import JobProvider, NormalizedJob
from app.services.job_providers.inference import (
    infer_region,
    infer_seniority,
    infer_work_mode,
    short_description,
)
from app.services.job_providers.text_cleanup import clean_html_text

REMOTIVE_API_URL = "https://remotive.com/api/remote-jobs"
USER_AGENT = "AI-Job-Tracker/1.0"


class RemotiveProvider(JobProvider):
    name = "Remotive"
    source_key = "remotive"

    def fetch_jobs(
        self,
        *,
        keyword: str | None = None,
        limit: int = 100,
        location_slug: str | None = None,
    ) -> list[NormalizedJob]:
        _ = location_slug
        params: dict[str, str] = {"limit": str(min(max(limit, 1), 100))}
        if keyword and keyword.strip():
            params["search"] = keyword.strip()
            params["category"] = "software-dev"
        query = urllib.parse.urlencode(params)
        url = f"{REMOTIVE_API_URL}?{query}" if query else REMOTIVE_API_URL
        request = urllib.request.Request(
            url,
            headers={"User-Agent": USER_AGENT},
        )
        with urllib.request.urlopen(request, timeout=12) as response:
            payload = json.loads(response.read().decode("utf-8"))

        raw_jobs = payload.get("jobs")
        if not isinstance(raw_jobs, list):
            raise ValueError("Unexpected Remotive API response")

        results: list[NormalizedJob] = []
        for raw in raw_jobs:
            if not isinstance(raw, dict):
                continue
            job_id = str(raw.get("id", "")).strip()
            title = str(raw.get("title", "")).strip()
            company = str(raw.get("company_name", "")).strip()
            url = str(raw.get("url", "")).strip()
            if not (job_id and title and company and url):
                continue

            location = str(raw.get("candidate_required_location") or "Remote").strip()
            description = clean_html_text(str(raw.get("description", "")))
            tags = [
                str(tag).strip()
                for tag in (raw.get("tags") or [])
                if str(tag).strip()
            ]
            haystack = f"{title} {description} {' '.join(tags)} {location}"

            results.append(
                NormalizedJob(
                    id=f"remotive:{job_id}",
                    title=title,
                    company=company,
                    location=location,
                    salary=(str(raw.get("salary") or "").strip() or None),
                    source=self.name,
                    url=url,
                    description=short_description(description),
                    tags=tags[:12],
                    work_mode=infer_work_mode(haystack),
                    region=infer_region(location, haystack),
                    seniority=infer_seniority(title, haystack),
                )
            )
        return results[:limit]
