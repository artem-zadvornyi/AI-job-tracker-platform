"""
Profesia.sk HTML scraping provider for Slovakia-focused job listings.
"""

from __future__ import annotations

import urllib.error
import urllib.request
from http.client import HTTPResponse
from app.services.job_providers.base import JobProvider, NormalizedJob
from app.services.job_providers.inference import infer_seniority, infer_work_mode, short_description
from app.services.job_providers.profesia_diagnostics import (
    ProfesiaFetchDiagnostics,
    ProfesiaRequestDiagnostics,
    detect_blocked_html,
    detect_parse_failure,
    summarize_profesia_status,
)
from app.services.job_providers.profesia_keywords import expand_profesia_search_terms
from app.services.job_providers.profesia_parser import (
    ProfesiaRawJob,
    build_search_url,
    parse_listing_html,
)

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
REQUEST_TIMEOUT = 15
MAX_SAMPLE_ITEMS = 5
MAX_SEARCH_ATTEMPTS = 6


class ProfesiaProvider(JobProvider):
    name = "Profesia"
    source_key = "profesia"
    last_fetch_diagnostics: ProfesiaFetchDiagnostics | None = None

    def fetch_jobs(
        self,
        *,
        keyword: str | None = None,
        limit: int = 100,
        location_slug: str | None = None,
    ) -> list[NormalizedJob]:
        self.last_fetch_diagnostics = None
        if not keyword or not keyword.strip():
            self._set_fetch_status("empty", "Profesia: no keyword provided")
            return []

        search_terms = expand_profesia_search_terms(keyword)
        session = ProfesiaFetchDiagnostics(keywords_tried=search_terms)
        results: list[NormalizedJob] = []
        seen_offer_ids: set[str] = set()
        blocked_any = False
        parse_failed_any = False
        http_error_any = False

        for term in search_terms[:MAX_SEARCH_ATTEMPTS]:
            if len(results) >= limit:
                break
            url = build_search_url(term, location_slug=location_slug)
            request_diag = ProfesiaRequestDiagnostics(
                request_url=url,
                search_term=term,
            )
            try:
                html, status = self._fetch_html_with_status(url)
                request_diag.http_status = status
                request_diag.raw_response_bytes = len(html.encode("utf-8", errors="replace"))
                raw_jobs = parse_listing_html(html)
                if detect_blocked_html(html, status) and not raw_jobs:
                    blocked_any = True
                    request_diag.error = "Profesia blocked or unavailable"
                    session.requests.append(request_diag)
                    continue
                request_diag.parsed_jobs_count = len(raw_jobs)
                request_diag.sample_titles = [j.title for j in raw_jobs[:MAX_SAMPLE_ITEMS]]
                request_diag.sample_locations = [
                    j.location for j in raw_jobs[:MAX_SAMPLE_ITEMS]
                ]

                if detect_parse_failure(html, len(raw_jobs)):
                    parse_failed_any = True
                    request_diag.error = "Parsing failed (listings present on page)"

                for raw in raw_jobs:
                    if raw.offer_id in seen_offer_ids:
                        continue
                    seen_offer_ids.add(raw.offer_id)
                    job = self._normalize_raw(raw)
                    results.append(job)
                    if len(results) >= limit:
                        break
            except urllib.error.HTTPError as exc:
                http_error_any = True
                request_diag.http_status = exc.code
                request_diag.error = f"HTTP {exc.code}: {exc.reason}"
                if exc.code in (403, 429):
                    blocked_any = True
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                http_error_any = True
                request_diag.error = str(exc)[:120]
            finally:
                session.requests.append(request_diag)

        session.total_parsed_unique = len(results)
        status, message = summarize_profesia_status(
            diagnostics=session,
            blocked=blocked_any and len(results) == 0,
            parse_failed=parse_failed_any and len(results) == 0,
            had_http_error=http_error_any and len(results) == 0,
        )
        session.status = status
        session.error_summary = message
        self.last_fetch_diagnostics = session
        self._set_fetch_status(status, message)

        return results[:limit]

    def _normalize_raw(self, raw: ProfesiaRawJob) -> NormalizedJob:
        haystack = f"{raw.title} {raw.location} {raw.salary or ''}"
        work_mode = raw.work_mode_hint or infer_work_mode(haystack)
        description_parts = [raw.title, raw.company, raw.location]
        if raw.salary:
            description_parts.append(raw.salary)
        if raw.posted_date:
            description_parts.append(f"Posted: {raw.posted_date}")

        return NormalizedJob(
            id=f"profesia:{raw.offer_id}",
            title=raw.title,
            company=raw.company,
            location=raw.location,
            salary=raw.salary,
            source="Profesia",
            url=raw.url,
            description=short_description(" · ".join(description_parts)),
            tags=["slovakia", "profesia"],
            work_mode=work_mode,
            region="slovakia",
            seniority=infer_seniority(raw.title, haystack),
            posted_date=raw.posted_date,
        )

    def _fetch_html_with_status(self, url: str) -> tuple[str, int]:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "sk,en;q=0.8",
            },
        )
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            if not isinstance(response, HTTPResponse):
                status = 200
            else:
                status = response.status
            charset = response.headers.get_content_charset() or "utf-8"
            body = response.read().decode(charset, errors="replace")
            return body, status
