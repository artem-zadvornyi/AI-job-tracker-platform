"""
Heuristics for work mode, region, and seniority from job text.
"""

from __future__ import annotations

from app.services.job_providers.text_cleanup import clean_html_text, short_description

IRRELEVANT_TERMS = (
    "sales",
    "marketing",
    "customer support",
    "customer service",
    "writer",
    "copywriter",
    "designer",
    "graphic design",
    "video editor",
    "recruiter",
    "recruitment",
    "account executive",
    "business development",
)

EUROPE_MARKERS = (
    "europe",
    "european",
    " eu ",
    "emea",
    "uk",
    "united kingdom",
    "germany",
    "france",
    "spain",
    "italy",
    "netherlands",
    "poland",
    "portugal",
    "austria",
    "switzerland",
    "sweden",
    "norway",
    "denmark",
    "finland",
    "ireland",
    "belgium",
    "czech",
    "romania",
    "hungary",
    "berlin",
    "london",
    "paris",
    "amsterdam",
)

USA_MARKERS = (
    "usa",
    "u.s.",
    "united states",
    " us ",
    "us-only",
    "us only",
    "north america",
    "america",
    "california",
    "new york",
    "texas",
    "washington",
    "colorado",
)

WORLDWIDE_MARKERS = (
    "worldwide",
    "anywhere",
    "global",
    "work from anywhere",
    "any location",
)

JUNIOR_MARKERS = (
    "junior",
    "entry",
    "entry-level",
    "graduate",
    "intern",
    "internship",
    "trainee",
    "associate",
)

MID_MARKERS = (
    "mid-level",
    "mid level",
    "software engineer",
    "developer",
    "engineer ii",
    "backend engineer",
    "full stack",
    "fullstack",
)

SENIOR_MARKERS = (
    "senior",
    "staff",
    "lead",
    "principal",
    "architect",
    "head of",
    "director",
)

POLAND_MARKERS = (
    "poland",
    "polska",
    "warsaw",
    "warszawa",
    "kraków",
    "krakow",
    "wrocław",
    "wroclaw",
    "gdańsk",
    "gdansk",
    "poznań",
    "poznan",
    "katowice",
    "łódź",
    "lodz",
)

SLOVAKIA_MARKERS = (
    "slovakia",
    "slovak republic",
    "slovenská republika",
    "slovenska republika",
    "slovensko",
    "bratislava",
    "košice",
    "kosice",
    "žilina",
    "zilina",
    "trnava",
    "nitra",
    "prešov",
    "presov",
    "banská bystrica",
    "banska bystrica",
    "banská",
    "banska",
    "trenčín",
    "trencin",
    "profesia",
)

CZECHIA_MARKERS = (
    "czech",
    "czechia",
    "czech republic",
    "česko",
    "cesko",
    "prague",
    "praha",
    "brno",
    "ostrava",
)

GERMANY_MARKERS = (
    "germany",
    "deutschland",
    "berlin",
    "munich",
    "münchen",
    "munchen",
    "hamburg",
    "frankfurt",
    "cologne",
    "köln",
    "koln",
    "stuttgart",
    "düsseldorf",
    "dusseldorf",
)

AUSTRIA_MARKERS = (
    "austria",
    "österreich",
    "osterreich",
    "vienna",
    "wien",
    "salzburg",
    "graz",
    "linz",
)

TARGET_COUNTRY_MARKERS: dict[str, tuple[str, ...]] = {
    "slovakia": SLOVAKIA_MARKERS,
    "czechia": CZECHIA_MARKERS,
    "germany": GERMANY_MARKERS,
    "austria": AUSTRIA_MARKERS,
    "poland": POLAND_MARKERS,
    "usa": USA_MARKERS,
    "europe": EUROPE_MARKERS,
    "worldwide": WORLDWIDE_MARKERS,
}


def infer_work_mode(haystack: str) -> str:
    text = f" {haystack.lower()} "
    if "hybrid" in text:
        return "hybrid"
    if any(
        term in text
        for term in (" on-site", " onsite", "on site", " in-office", " in office")
    ):
        return "onsite"
    if "remote" in text or "work from home" in text or "wfh" in text:
        return "remote"
    return "unknown"


def infer_region(location: str, haystack: str) -> str:
    text = f" {location.lower()} {haystack.lower()} "
    if any(marker in text for marker in SLOVAKIA_MARKERS):
        return "slovakia"
    if any(marker in text for marker in CZECHIA_MARKERS):
        return "czechia"
    if any(marker in text for marker in POLAND_MARKERS):
        return "poland"
    if any(marker in text for marker in GERMANY_MARKERS):
        return "germany"
    if any(marker in text for marker in AUSTRIA_MARKERS):
        return "austria"
    if any(marker in text for marker in WORLDWIDE_MARKERS):
        return "worldwide"
    if any(marker in text for marker in USA_MARKERS):
        return "usa"
    if any(marker in text for marker in EUROPE_MARKERS):
        return "europe"
    if "remote" in text and "europe" not in text and "usa" not in text:
        return "worldwide"
    return "unknown"


def matches_target_country(
    location: str,
    haystack: str,
    region: str,
    target: str,
) -> bool:
    """Return True when a job matches a target country/region."""
    text = f" {location.lower()} {haystack.lower()} "
    if target == "worldwide":
        return region in ("worldwide", "unknown") or any(
            marker in text for marker in WORLDWIDE_MARKERS
        )
    if target == "europe":
        return region in (
            "europe",
            "worldwide",
            "unknown",
            "slovakia",
            "czechia",
            "germany",
            "austria",
            "poland",
        ) or any(marker in text for marker in EUROPE_MARKERS)
    if target == "usa":
        return region in ("usa", "worldwide", "unknown") or any(
            marker in text for marker in USA_MARKERS
        )
    if target in TARGET_COUNTRY_MARKERS:
        if region == target:
            return True
        return any(marker in text for marker in TARGET_COUNTRY_MARKERS[target])
    return False


def is_remote_for_country(location: str, haystack: str, target: str) -> bool:
    """Remote job explicitly tied to a country (strict-mode allowance)."""
    text = f" {location.lower()} {haystack.lower()} "
    if "remote" not in text and "work from home" not in text and "wfh" not in text:
        return False
    if target in TARGET_COUNTRY_MARKERS:
        return any(marker in text for marker in TARGET_COUNTRY_MARKERS[target])
    if target == "europe":
        return any(marker in text for marker in EUROPE_MARKERS)
    if target == "usa":
        return any(marker in text for marker in USA_MARKERS)
    return False


def infer_seniority(title: str, haystack: str) -> str:
    text = f" {title.lower()} {haystack.lower()} "
    if any(marker in text for marker in SENIOR_MARKERS):
        return "senior"
    if any(marker in text for marker in JUNIOR_MARKERS):
        return "junior"
    if any(marker in text for marker in MID_MARKERS):
        return "mid"
    return "unknown"


def is_irrelevant_role(title: str, haystack: str) -> bool:
    combined = f"{title.lower()} {haystack.lower()}"
    return any(term in combined for term in IRRELEVANT_TERMS)
