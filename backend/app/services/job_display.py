"""Display sanitization for job search results."""

from __future__ import annotations

from datetime import datetime, timezone

MAX_PLAUSIBLE_YEAR_SALARY = 2_000_000
MAX_PLAUSIBLE_MONTH_SALARY = 200_000
MAX_PLAUSIBLE_HOUR_SALARY = 2_000


def _looks_like_timestamp(value: float) -> bool:
    return value >= 1_000_000_000


def is_plausible_salary_amount(value: float | None, period: str) -> bool:
    if value is None:
        return False
    if _looks_like_timestamp(value):
        return False
    if period == "year":
        return 0 < value <= MAX_PLAUSIBLE_YEAR_SALARY
    if period == "month":
        return 0 < value <= MAX_PLAUSIBLE_MONTH_SALARY
    if period == "hour":
        return 0 < value <= MAX_PLAUSIBLE_HOUR_SALARY
    return 0 < value <= MAX_PLAUSIBLE_YEAR_SALARY


def format_posted_date(value: object | None) -> str | None:
    """Return ISO date string or None — never raw unix timestamps."""
    if value is None:
        return None

    if isinstance(value, (int, float)):
        timestamp = float(value)
        if timestamp > 1_000_000_000_000:
            timestamp /= 1000
        if timestamp > 1_000_000_000:
            return datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%Y-%m-%d")
        return None

    text = str(value).strip()
    if not text:
        return None

    if text.isdigit():
        timestamp = float(text)
        if timestamp > 1_000_000_000_000:
            timestamp /= 1000
        if timestamp > 1_000_000_000:
            return datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%Y-%m-%d")
        return None

    if len(text) >= 10 and text[4:5] == "-" and text[7:8] == "-":
        return text[:10]

    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed.strftime("%Y-%m-%d")
    except ValueError:
        return None


def sanitize_salary_fields(
    *,
    salary: str | None,
    salary_raw: str | None,
    salary_min: float | None,
    salary_max: float | None,
    currency: str | None,
    salary_period: str,
) -> tuple[str | None, str | None, float | None, float | None, str | None, str]:
    period = salary_period if salary_period in {"year", "month", "hour"} else "unknown"

    if salary_min is not None and not is_plausible_salary_amount(salary_min, period):
        salary_min = None
    if salary_max is not None and not is_plausible_salary_amount(salary_max, period):
        salary_max = None

    if salary_min is None and salary_max is None:
        return None, None, None, None, None, "unknown"

    display = salary
    if display and display.strip().isdigit():
        display = None

    return display, salary_raw, salary_min, salary_max, currency, period
