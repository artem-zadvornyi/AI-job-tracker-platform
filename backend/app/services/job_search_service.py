"""
Job search service — Remotive API integration with filtering and fallback.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from html import unescape

from app.schemas.job import JobSearchResult

REMOTIVE_API_URL = "https://remotive.com/api/remote-jobs"
MAX_RESULTS = 10
MIN_RESULTS_BEFORE_FALLBACK = 5

FALLBACK_KEYWORDS = ("Python", "Backend", "Software engineer")

IRRELEVANT_TERMS = (
    "sales",
    "marketing",
    "customer support",
    "customer service",
    "writer",
    "copywriter",
    "designer",
    "graphic design",
)

TECH_PREFER_TERMS = (
    "python",
    "backend",
    "back-end",
    "api",
    "django",
    "fastapi",
    "flask",
    "software engineer",
    "developer",
)

BACKEND_KEYWORD_HINTS = ("python", "backend", "django", "fastapi", "flask", "api")


def _strip_html(text: str) -> str:
    cleaned = re.sub(r"<[^>]+>", " ", text)
    cleaned = unescape(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _short_description(text: str, limit: int = 280) -> str:
    plain = _strip_html(text)
    if len(plain) <= limit:
        return plain
    return plain[: limit - 1].rstrip() + "…"


def _job_haystack(job: dict) -> str:
    tags = " ".join(job.get("tags") or [])
    return f"{job.get('title', '')} {_strip_html(job.get('description', ''))} {tags}".lower()


def _keyword_is_backend_focused(keyword: str) -> bool:
    lowered = keyword.lower()
    return any(hint in lowered for hint in BACKEND_KEYWORD_HINTS)


def _matches_keyword(job: dict, keyword: str, *, loose: bool = False) -> bool:
    needle = keyword.lower().strip()
    if not needle:
        return True

    haystack = _job_haystack(job)
    if needle in haystack:
        return True

    tokens = [token for token in re.split(r"\W+", needle) if len(token) > 2]
    if tokens and any(token in haystack for token in tokens):
        return True

    if loose:
        if any(term in haystack for term in TECH_PREFER_TERMS):
            return True
        if tokens and any(token[:4] in haystack for token in tokens if len(token) > 4):
            return True

    return False


def _is_irrelevant(job: dict) -> bool:
    title = job.get("title", "").lower()
    category = job.get("category", "").lower()
    combined = f"{title} {category}"
    return any(term in combined for term in IRRELEVANT_TERMS)


def _relevance_score(job: dict, keyword: str) -> int:
    haystack = _job_haystack(job)
    title = job.get("title", "").lower()
    keyword_lower = keyword.lower().strip()

    score = 0
    if keyword_lower and keyword_lower in haystack:
        score += 10
    elif keyword_lower and keyword_lower in title:
        score += 8
    elif keyword_lower:
        for token in re.split(r"\W+", keyword_lower):
            if len(token) > 2 and token in haystack:
                score += 4
            elif len(token) > 4 and token[:4] in haystack:
                score += 2

    for term in TECH_PREFER_TERMS:
        if term in haystack:
            score += 2

    return score


def _normalize_job(raw: dict, source: str = "Remotive") -> JobSearchResult:
    location = raw.get("candidate_required_location") or "Remote"
    salary = (raw.get("salary") or "").strip() or None
    tags = [str(tag).strip() for tag in (raw.get("tags") or []) if str(tag).strip()]

    return JobSearchResult(
        id=str(raw.get("id", "")),
        title=str(raw.get("title", "")).strip(),
        company=str(raw.get("company_name", "")).strip(),
        location=str(location).strip(),
        salary=salary,
        source=source,
        url=str(raw.get("url", "")).strip(),
        description=_short_description(str(raw.get("description", ""))),
        tags=tags[:8],
    )


def _demo_results(keyword: str) -> list[JobSearchResult]:
    base = keyword.strip() or "Software"
    return [
        JobSearchResult(
            id="demo-1",
            title=f"Senior {base} Engineer",
            company="Demo Labs",
            location="Remote · Worldwide",
            salary="$140k – $170k",
            source="Demo",
            url="https://example.com/jobs/demo-1",
            description=f"Demo listing for '{base}'. Build APIs and backend services with modern Python tooling.",
            tags=["python", "backend", "api"],
        ),
        JobSearchResult(
            id="demo-2",
            title=f"{base} Developer",
            company="Sample Startup",
            location="Remote · US/EU",
            salary="$120k – $150k",
            source="Demo",
            url="https://example.com/jobs/demo-2",
            description=f"Demo role focused on {base.lower()} development, FastAPI services, and cloud deployment.",
            tags=["fastapi", "developer"],
        ),
        JobSearchResult(
            id="demo-3",
            title=f"Backend {base} Specialist",
            company="Mock Systems",
            location="Remote",
            salary=None,
            source="Demo",
            url="https://example.com/jobs/demo-3",
            description="Demo fallback result shown when the Remotive API is unavailable.",
            tags=["backend", "software engineer"],
        ),
    ]


def _fetch_remotive_jobs() -> list[dict]:
    request = urllib.request.Request(
        REMOTIVE_API_URL,
        headers={"User-Agent": "AI-Job-Tracker/1.0"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        payload = json.loads(response.read().decode("utf-8"))
    jobs = payload.get("jobs")
    if not isinstance(jobs, list):
        raise ValueError("Unexpected Remotive API response")
    return jobs


def _matches_location(job: dict, location: str | None) -> bool:
    if not location or not location.strip():
        return True
    needle = location.lower().strip()
    candidate = str(job.get("candidate_required_location", "")).lower()
    return needle in candidate or candidate in needle or "worldwide" in candidate


def _collect_scored_jobs(
    raw_jobs: list[dict],
    *,
    keyword: str,
    location: str | None,
    loose: bool,
) -> list[tuple[int, dict]]:
    backend_focus = _keyword_is_backend_focused(keyword)
    scored: list[tuple[int, dict]] = []

    for job in raw_jobs:
        if _is_irrelevant(job):
            continue
        if not _matches_keyword(job, keyword, loose=loose):
            continue
        if not _matches_location(job, location):
            continue

        score = _relevance_score(job, keyword)
        if not loose and backend_focus and score <= 0:
            continue

        scored.append((score, job))

    scored.sort(key=lambda item: item[0], reverse=True)
    return scored


def _merge_scored_results(
    merged: dict[str, tuple[int, JobSearchResult]],
    scored: list[tuple[int, dict]],
) -> None:
    for score, job in scored:
        normalized = _normalize_job(job)
        if not (normalized.title and normalized.company and normalized.url):
            continue

        existing = merged.get(normalized.url)
        if existing is None or score > existing[0]:
            merged[normalized.url] = (score, normalized)


def search_jobs(
    *,
    keyword: str,
    location: str | None = None,
    remote: bool = True,
) -> list[JobSearchResult]:
    keyword = keyword.strip()
    if not keyword:
        return []

    _ = remote

    try:
        raw_jobs = _fetch_remotive_jobs()
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError):
        return _demo_results(keyword)

    merged: dict[str, tuple[int, JobSearchResult]] = {}

    primary = _collect_scored_jobs(
        raw_jobs, keyword=keyword, location=location, loose=False
    )
    _merge_scored_results(merged, primary)

    if len(merged) < MIN_RESULTS_BEFORE_FALLBACK:
        relaxed = _collect_scored_jobs(
            raw_jobs, keyword=keyword, location=location, loose=True
        )
        _merge_scored_results(merged, relaxed)

    if len(merged) < MIN_RESULTS_BEFORE_FALLBACK:
        for fallback_keyword in FALLBACK_KEYWORDS:
            if fallback_keyword.lower() == keyword.lower():
                continue
            broader = _collect_scored_jobs(
                raw_jobs,
                keyword=fallback_keyword,
                location=location,
                loose=True,
            )
            _merge_scored_results(merged, broader)
            if len(merged) >= MAX_RESULTS:
                break

    ranked = sorted(merged.values(), key=lambda item: item[0], reverse=True)
    return [result for _, result in ranked[:MAX_RESULTS]]
