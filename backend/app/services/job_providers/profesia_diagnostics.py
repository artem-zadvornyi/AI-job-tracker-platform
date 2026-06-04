"""
Profesia.sk fetch diagnostics for search debugging.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ProfesiaRequestDiagnostics:
    request_url: str
    http_status: int | None = None
    raw_response_bytes: int = 0
    parsed_jobs_count: int = 0
    sample_titles: list[str] = field(default_factory=list)
    sample_locations: list[str] = field(default_factory=list)
    error: str | None = None
    search_term: str | None = None


@dataclass
class ProfesiaFetchDiagnostics:
    """Aggregated Profesia fetch session (may try multiple search terms)."""

    keywords_tried: list[str] = field(default_factory=list)
    requests: list[ProfesiaRequestDiagnostics] = field(default_factory=list)
    total_parsed_unique: int = 0
    status: str = "empty"
    error_summary: str | None = None

    def primary_request(self) -> ProfesiaRequestDiagnostics | None:
        return self.requests[0] if self.requests else None


BLOCKED_MARKERS = (
    "captcha",
    "cf-browser-verification",
    "cloudflare ray id",
    "checking your browser",
    "access denied",
    "prístup bol zamietnutý",
    "please enable cookies",
    "ddos protection",
)


def detect_blocked_html(html: str, http_status: int | None) -> bool:
    if http_status in (403, 429, 503):
        return True
    lowered = html[:8000].lower()
    return any(marker in lowered for marker in BLOCKED_MARKERS)


def detect_parse_failure(html: str, parsed_count: int) -> bool:
    if parsed_count > 0:
        return False
    if "list-row" in html:
        return True
    if "offer" in html and "/praca/" in html and "class='title'" in html:
        return True
    return False


def summarize_profesia_status(
    *,
    diagnostics: ProfesiaFetchDiagnostics,
    blocked: bool,
    parse_failed: bool,
    had_http_error: bool,
) -> tuple[str, str | None]:
    if blocked:
        return "blocked", "Profesia blocked or unavailable"
    if had_http_error:
        return "error", diagnostics.error_summary or "Profesia HTTP error"
    if diagnostics.total_parsed_unique > 0:
        return "success", None
    if parse_failed:
        return "error", "Profesia parsing failed (page had listings but 0 parsed)"
    if diagnostics.requests and all(r.parsed_jobs_count == 0 for r in diagnostics.requests):
        last = diagnostics.requests[-1]
        if last.raw_response_bytes > 0:
            return "empty", "Profesia returned pages but no matching job listings"
    return "empty", diagnostics.error_summary or "Profesia returned 0 jobs"
