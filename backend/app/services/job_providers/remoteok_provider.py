"""
RemoteOK public API provider.
"""

from __future__ import annotations

import json
import re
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

REMOTEOK_API_URL = "https://remoteok.com/api"
USER_AGENT = "AI-Job-Tracker/1.0"


class RemoteOKProvider(JobProvider):
    name = "RemoteOK"
    source_key = "remoteok"

    def fetch_jobs(
        self,
        *,
        keyword: str | None = None,
        limit: int = 100,
        location_slug: str | None = None,
    ) -> list[NormalizedJob]:
        _ = location_slug
        params: dict[str, str] = {}
        if keyword and keyword.strip():
            tag = re.sub(r"\s+", "", keyword.strip().lower())
            if tag:
                params["tags"] = tag
        query = urllib.parse.urlencode(params)
        url = f"{REMOTEOK_API_URL}?{query}" if query else REMOTEOK_API_URL
        request = urllib.request.Request(
            url,
            headers={"User-Agent": USER_AGENT},
        )
        with urllib.request.urlopen(request, timeout=12) as response:
            payload = json.loads(response.read().decode("utf-8"))

        if not isinstance(payload, list):
            raise ValueError("Unexpected RemoteOK API response")

        results: list[NormalizedJob] = []
        for raw in payload:
            if not isinstance(raw, dict):
                continue
            # First item is metadata (no position field)
            title = str(raw.get("position") or raw.get("title") or "").strip()
            if not title:
                continue

            job_id = str(raw.get("id", "")).strip()
            company = str(raw.get("company") or "").strip()
            url = str(raw.get("url") or raw.get("apply_url") or "").strip()
            if not (job_id and company and url):
                continue

            location = str(raw.get("location") or "Remote").strip()
            tags_raw = raw.get("tags") or []
            if isinstance(tags_raw, str):
                tags = [t.strip() for t in tags_raw.split(",") if t.strip()]
            elif isinstance(tags_raw, list):
                tags = [str(t).strip() for t in tags_raw if str(t).strip()]
            else:
                tags = []

            raw_description = clean_html_text(str(raw.get("description") or ""))
            description = short_description(raw_description)
            haystack = f"{title} {raw_description} {' '.join(tags)} {location}"

            salary: str | None = None
            if raw.get("salary_min") or raw.get("salary_max"):
                salary_min = raw.get("salary_min")
                salary_max = raw.get("salary_max")
                if salary_min and salary_max:
                    salary = f"${salary_min} – ${salary_max}"
                elif salary_min:
                    salary = f"from ${salary_min}"
                elif salary_max:
                    salary = f"up to ${salary_max}"
            else:
                salary_text = str(raw.get("salary") or "").strip()
                salary = salary_text or None

            results.append(
                NormalizedJob(
                    id=f"remoteok:{job_id}",
                    title=title,
                    company=company,
                    location=location,
                    salary=salary,
                    source=self.name,
                    url=url,
                    description=description,
                    tags=tags[:12],
                    work_mode=infer_work_mode(haystack),
                    region=infer_region(location, haystack),
                    seniority=infer_seniority(title, haystack),
                )
            )
        return results[:limit]
