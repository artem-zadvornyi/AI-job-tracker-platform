"""
Parse Profesia.sk job listing HTML into structured records.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html import unescape
from urllib.parse import quote_plus, urljoin

from app.services.job_providers.text_cleanup import clean_html_text

PROFESIA_BASE_URL = "https://www.profesia.sk"
IT_CATEGORY_PATH = "informacne-technologie"

JOB_LINK_RE = re.compile(
    r'href=["\'](?P<href>(?:/|&#x2F;|&#47;)[^"\']*?/O\d+[^"\']*)["\'][^>]*>\s*'
    r"<span\s+class=['\"]title['\"]>(?P<title>[^<]+)</span>",
    flags=re.IGNORECASE,
)
LIST_ROW_RE = re.compile(
    r"<li\s+class=['\"]list-row['\"][^>]*>(.*?)</li>",
    flags=re.IGNORECASE | re.DOTALL,
)
OFFER_ID_RE = re.compile(r"/O(?P<id>\d+)", flags=re.IGNORECASE)
EMPLOYER_RE = re.compile(
    r"<span\s+class=['\"]employer['\"]>(?P<employer>[^<]+)</span>",
    flags=re.IGNORECASE,
)
LOCATION_RE = re.compile(
    r"<span[^>]*class=['\"]job-location['\"][^>]*(?:title=['\"](?P<title>[^'\"]+)['\"][^>]*)?>"
    r"(?P<text>[^<]*)</span>",
    flags=re.IGNORECASE,
)
SALARY_RE = re.compile(
    r"<span\s+class=['\"]label\s+label-bordered\s+green[^'\"]*['\"][^>]*>"
    r"(?:.*?)?(?P<salary>[\d\s]+EUR[^<]*)</span>",
    flags=re.IGNORECASE | re.DOTALL,
)
POSTED_RE = re.compile(
    r"<span[^>]*class=['\"]info['\"][^>]*>\s*<strong>(?P<posted>[^<]+)</strong>",
    flags=re.IGNORECASE,
)
REMOTE_LABEL_RE = re.compile(
    r"(home office|hybrid|homeoffice|z domu|remote|práca z domu|praca z domu)",
    flags=re.IGNORECASE,
)


@dataclass(frozen=True)
class ProfesiaRawJob:
    offer_id: str
    title: str
    company: str
    location: str
    salary: str | None
    url: str
    posted_date: str | None
    work_mode_hint: str | None


def slugify_keyword(keyword: str) -> str:
    slug = re.sub(r"[^\w\s-]", "", keyword.lower().strip())
    slug = re.sub(r"[\s_]+", "-", slug)
    return slug.strip("-") or "developer"


def build_search_url(
    keyword: str,
    *,
    location_slug: str | None = None,
) -> str:
    """Build Profesia IT search URL using search_anywhere (path slug is ignored by site)."""
    term = keyword.strip()
    if not term:
        term = "developer"
    query = quote_plus(term)
    if location_slug:
        base = f"{PROFESIA_BASE_URL}/praca/{location_slug}/{IT_CATEGORY_PATH}/"
    else:
        base = f"{PROFESIA_BASE_URL}/praca/{IT_CATEGORY_PATH}/"
    return f"{base}?search_anywhere={query}"


def _normalize_row_html(row_html: str) -> str:
    return unescape(row_html)


def _decode_href(href: str) -> str:
    decoded = unescape(href)
    return decoded.replace("&#x2F;", "/").replace("&#x3F;", "?").replace("&#47;", "/")


def _infer_work_mode(text: str) -> str:
    lowered = text.lower()
    if "hybrid" in lowered:
        return "hybrid"
    if REMOTE_LABEL_RE.search(lowered):
        return "remote"
    return "unknown"


def _parse_list_row(row_html: str) -> ProfesiaRawJob | None:
    normalized = _normalize_row_html(row_html)
    link_match = JOB_LINK_RE.search(normalized)
    if not link_match:
        return None

    href = _decode_href(link_match.group("href"))
    title = clean_html_text(link_match.group("title"))
    offer_match = OFFER_ID_RE.search(href)
    if not offer_match or not title:
        return None

    employer_match = EMPLOYER_RE.search(normalized)
    company = clean_html_text(employer_match.group("employer")) if employer_match else ""

    location_match = LOCATION_RE.search(normalized)
    if location_match:
        location = clean_html_text(
            location_match.group("title") or location_match.group("text") or ""
        )
    else:
        location = ""

    salary_match = SALARY_RE.search(normalized)
    salary = clean_html_text(salary_match.group("salary")) if salary_match else None

    posted_match = POSTED_RE.search(normalized)
    posted_date = clean_html_text(posted_match.group("posted")) if posted_match else None

    if not company:
        return None

    absolute_url = urljoin(PROFESIA_BASE_URL, href.split("?")[0])
    work_mode_hint = _infer_work_mode(normalized)

    return ProfesiaRawJob(
        offer_id=offer_match.group("id"),
        title=title,
        company=company,
        location=location or "Slovensko",
        salary=salary,
        url=absolute_url,
        posted_date=posted_date,
        work_mode_hint=work_mode_hint,
    )


def parse_listing_html(html: str) -> list[ProfesiaRawJob]:
    """Parse Profesia listing page HTML. Returns empty list if structure changed."""
    if not html:
        return []

    normalized_page = _normalize_row_html(html)
    if "list-row" not in normalized_page and "list-row" not in html:
        return []

    jobs: list[ProfesiaRawJob] = []
    seen_ids: set[str] = set()

    for row_match in LIST_ROW_RE.finditer(html):
        parsed = _parse_list_row(row_match.group(1))
        if parsed is None or parsed.offer_id in seen_ids:
            continue
        seen_ids.add(parsed.offer_id)
        jobs.append(parsed)

    return jobs
