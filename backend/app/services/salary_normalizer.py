"""
Parse and normalize job salary strings into comparable numeric fields.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from app.services.job_providers.base import NormalizedJob

SalaryPeriod = Literal["year", "month", "hour", "unknown"]
SalaryCurrency = Literal["EUR", "USD", "GBP", "PLN"]

CURRENCY_SYMBOLS: dict[str, SalaryCurrency] = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
}

CURRENCY_ALIASES: dict[str, SalaryCurrency] = {
    "usd": "USD",
    "us$": "USD",
    "eur": "EUR",
    "euro": "EUR",
    "euros": "EUR",
    "gbp": "GBP",
    "pln": "PLN",
    "usd/year": "USD",
    "eur/year": "EUR",
}

# Monthly thresholds above which a salary is likely mislabeled (major currencies).
SUSPICIOUS_MONTHLY_MAX: dict[str, float] = {
    "EUR": 15_000,
    "USD": 15_000,
    "GBP": 15_000,
    "PLN": 65_000,
}
SUSPICIOUS_YEARLY_MIN = 12_000

PERIOD_PATTERNS: tuple[tuple[re.Pattern[str], SalaryPeriod], ...] = (
    (re.compile(r"/\s*hour|per\s*hour|/hr\b|/h\b|hourly", re.I), "hour"),
    (re.compile(r"/\s*month|per\s*month|monthly|/mo\b", re.I), "month"),
    (re.compile(r"/\s*year|per\s*year|annually|annual|/yr\b|yearly", re.I), "year"),
)

RANGE_RE = re.compile(
    r"(?:(?P<left_cur>[$€£]|USD|EUR|GBP|PLN)\s*)?"
    r"(?P<left>[\d.,]+k?)"
    r"\s*[-–—]\s*"
    r"(?:(?P<right_cur>[$€£]|USD|EUR|GBP|PLN)\s*)?"
    r"(?P<right>[\d.,]+k?)",
    re.I,
)
FROM_RE = re.compile(
    r"(?:from|starting\s*(?:at|from)?|min(?:imum)?\.?)\s*"
    r"(?P<amount>[\d.,]+k?)\s*(?P<currency>[$€£]|USD|EUR|GBP|PLN)?",
    re.I,
)
UPTO_RE = re.compile(
    r"(?:up\s*to|max(?:imum)?\.?)\s*"
    r"(?P<amount>[\d.,]+k?)\s*(?P<currency>[$€£]|USD|EUR|GBP|PLN)?",
    re.I,
)
SINGLE_RE = re.compile(
    r"(?P<currency>[$€£]|USD|EUR|GBP|PLN)\s*(?P<amount>[\d.,]+k?)"
    r"|(?P<amount2>[\d.,]+k?)\s*(?P<currency2>[$€£]|USD|EUR|GBP|PLN)",
    re.I,
)


@dataclass(frozen=True)
class ParsedSalary:
    salary_raw: str | None
    salary_min: float | None
    salary_max: float | None
    currency: SalaryCurrency | None
    salary_period: SalaryPeriod
    period_uncertain: bool = False


def _parse_amount(text: str) -> float | None:
    cleaned = text.strip().lower().replace(",", "").replace(" ", "")
    if not cleaned:
        return None
    multiplier = 1.0
    if cleaned.endswith("k"):
        multiplier = 1000.0
        cleaned = cleaned[:-1]
    try:
        return float(cleaned) * multiplier
    except ValueError:
        return None


def _normalize_currency(token: str | None) -> SalaryCurrency | None:
    if not token:
        return None
    token = token.strip()
    if token in CURRENCY_SYMBOLS:
        return CURRENCY_SYMBOLS[token]
    alias = CURRENCY_ALIASES.get(token.lower().rstrip("/"))
    if alias:
        return alias
    upper = token.upper()
    if upper in ("USD", "EUR", "GBP", "PLN"):
        return upper  # type: ignore[return-value]
    return None


def parse_period_token(token: str | None) -> SalaryPeriod:
    if not token:
        return "unknown"
    normalized = token.strip().lower().replace("-", "_")
    if normalized in {"month", "monthly", "mo", "per_month", "m"}:
        return "month"
    if normalized in {"year", "yearly", "annual", "annually", "yr", "per_year", "y"}:
        return "year"
    if normalized in {"hour", "hourly", "hr", "per_hour", "h"}:
        return "hour"
    if "month" in normalized:
        return "month"
    if "year" in normalized or "annual" in normalized:
        return "year"
    if "hour" in normalized:
        return "hour"
    return "unknown"


def parse_period_from_salary_dict(salary: dict) -> SalaryPeriod:
    """Read explicit period/unit fields from a provider salary object."""
    for key in (
        "period",
        "salaryPeriod",
        "salary_period",
        "unit",
        "timeUnit",
        "paymentPeriod",
        "interval",
    ):
        value = salary.get(key)
        if value is None:
            continue
        period = parse_period_token(str(value))
        if period != "unknown":
            return period
    return "unknown"


def _detect_period(text: str) -> SalaryPeriod:
    for pattern, period in PERIOD_PATTERNS:
        if pattern.search(text):
            return period
    return "unknown"


def _infer_period_from_amount(amount: float | None) -> SalaryPeriod:
    """
    Conservative inference — avoid guessing monthly from mid-range numbers.
    """
    if amount is None:
        return "unknown"
    if amount >= 50_000:
        return "year"
    if amount < 500:
        return "hour"
    return "unknown"


def is_suspicious_salary(parsed: ParsedSalary) -> bool:
    """Detect likely period mislabeling."""
    if parsed.salary_min is None and parsed.salary_max is None:
        return False

    high = parsed.salary_max or parsed.salary_min
    low = parsed.salary_min or parsed.salary_max
    currency = parsed.currency or "EUR"

    if parsed.salary_period == "month" and high is not None:
        limit = SUSPICIOUS_MONTHLY_MAX.get(currency, SUSPICIOUS_MONTHLY_MAX["EUR"])
        if high > limit:
            return True

    if parsed.salary_period == "year" and low is not None:
        if currency in SUSPICIOUS_MONTHLY_MAX and low < SUSPICIOUS_YEARLY_MIN:
            return True

    return False


def apply_salary_sanity_guards(parsed: ParsedSalary) -> ParsedSalary:
    """
    Downgrade confident period labels when values look impossible.
    Never mutates numeric amounts — only period certainty.
    """
    if is_suspicious_salary(parsed):
        return replace(
            parsed,
            salary_period="unknown",
            period_uncertain=True,
        )

    if parsed.salary_period != "unknown":
        return parsed

    if parsed.salary_min is None and parsed.salary_max is None:
        return parsed

    return replace(parsed, period_uncertain=True)


def parse_salary(raw: str | None) -> ParsedSalary:
    """Parse a salary string; never raises."""
    if not raw or not str(raw).strip():
        return ParsedSalary(None, None, None, None, "unknown")

    text = str(raw).strip()
    try:
        period = _detect_period(text)
        currency: SalaryCurrency | None = None

        range_match = RANGE_RE.search(text)
        if range_match:
            salary_min = _parse_amount(range_match.group("left"))
            salary_max = _parse_amount(range_match.group("right"))
            currency = (
                _normalize_currency(range_match.group("left_cur"))
                or _normalize_currency(range_match.group("right_cur"))
            )
            if period == "unknown":
                period = _infer_period_from_amount(salary_max or salary_min)
            parsed = ParsedSalary(text, salary_min, salary_max, currency, period)
            return apply_salary_sanity_guards(parsed)

        from_match = FROM_RE.search(text)
        if from_match:
            salary_min = _parse_amount(from_match.group("amount"))
            currency = _normalize_currency(from_match.group("currency"))
            if period == "unknown":
                period = _infer_period_from_amount(salary_min)
            parsed = ParsedSalary(text, salary_min, None, currency, period)
            return apply_salary_sanity_guards(parsed)

        upto_match = UPTO_RE.search(text)
        if upto_match:
            salary_max = _parse_amount(upto_match.group("amount"))
            currency = _normalize_currency(upto_match.group("currency"))
            if period == "unknown":
                period = _infer_period_from_amount(salary_max)
            parsed = ParsedSalary(text, None, salary_max, currency, period)
            return apply_salary_sanity_guards(parsed)

        single_match = SINGLE_RE.search(text)
        if single_match:
            amount_text = single_match.group("amount") or single_match.group("amount2")
            currency_token = single_match.group("currency") or single_match.group(
                "currency2"
            )
            amount = _parse_amount(amount_text or "")
            currency = _normalize_currency(currency_token)
            if period == "unknown":
                period = _infer_period_from_amount(amount)
            parsed = ParsedSalary(text, amount, amount, currency, period)
            return apply_salary_sanity_guards(parsed)

        numbers = re.findall(r"[\d.,]+k?", text, flags=re.I)
        if numbers:
            amounts = [_parse_amount(value) for value in numbers]
            amounts = [value for value in amounts if value is not None]
            if amounts:
                salary_min = min(amounts)
                salary_max = max(amounts) if len(amounts) > 1 else amounts[0]
                for symbol, code in CURRENCY_SYMBOLS.items():
                    if symbol in text:
                        currency = code
                        break
                if currency is None:
                    for alias, code in CURRENCY_ALIASES.items():
                        if alias in text.lower():
                            currency = code
                            break
                if period == "unknown":
                    period = _infer_period_from_amount(salary_max)
                parsed = ParsedSalary(
                    text,
                    salary_min,
                    salary_max if salary_max != salary_min else salary_min,
                    currency,
                    period,
                )
                return apply_salary_sanity_guards(parsed)
    except Exception:
        pass

    return ParsedSalary(text, None, None, None, "unknown", period_uncertain=True)


def build_parsed_salary(
    *,
    raw: str | None = None,
    salary_min: float | None = None,
    salary_max: float | None = None,
    currency: str | None = None,
    salary_period: SalaryPeriod = "unknown",
) -> ParsedSalary:
    """Build parsed salary from structured provider fields or raw text."""
    normalized_currency = _normalize_currency(currency) if currency else None
    if salary_min is not None or salary_max is not None:
        period: SalaryPeriod = salary_period
        # Do not infer period from amount when provider left it unknown.
        parsed = ParsedSalary(
            raw,
            salary_min,
            salary_max,
            normalized_currency,
            period,
            period_uncertain=period == "unknown",
        )
        return apply_salary_sanity_guards(parsed)
    return parse_salary(raw)


def finalize_parsed_salary(
    *,
    salary: str | None = None,
    salary_raw: str | None = None,
    salary_min: float | None = None,
    salary_max: float | None = None,
    currency: str | None = None,
    salary_period: str = "unknown",
) -> ParsedSalary:
    """Single entry point for display + filtering."""
    period: SalaryPeriod = (
        salary_period if salary_period in {"year", "month", "hour", "unknown"} else "unknown"
    )
    if salary_min is not None or salary_max is not None:
        parsed = build_parsed_salary(
            raw=salary_raw or salary,
            salary_min=salary_min,
            salary_max=salary_max,
            currency=currency,
            salary_period=period,
        )
    else:
        parsed = parse_salary(salary_raw or salary)
    return apply_salary_sanity_guards(parsed)


def format_salary_display(parsed: ParsedSalary) -> str | None:
    """Human-readable salary for job cards, Telegram, and alerts."""
    if parsed.salary_min is None and parsed.salary_max is None:
        if parsed.salary_raw and parsed.salary_raw.strip():
            return parsed.salary_raw.strip()
        return None

    symbol = ""
    if parsed.currency == "USD":
        symbol = "$"
    elif parsed.currency == "EUR":
        symbol = "€"
    elif parsed.currency == "GBP":
        symbol = "£"
    elif parsed.currency == "PLN":
        symbol = ""

    def fmt(value: float) -> str:
        if value >= 1000 and parsed.salary_period == "year":
            compact = value / 1000
            if compact == int(compact):
                return f"{symbol}{int(compact)}k"
            return f"{symbol}{compact:.0f}k"
        if value == int(value):
            return f"{symbol}{int(value)}"
        return f"{symbol}{value:g}"

    currency_suffix = f" {parsed.currency}" if parsed.currency == "PLN" else ""

    if parsed.salary_period == "unknown" or parsed.period_uncertain:
        if parsed.salary_min is not None and parsed.salary_max is not None:
            if parsed.salary_min == parsed.salary_max:
                amount = f"{fmt(parsed.salary_min)}{currency_suffix}".strip()
            else:
                amount = (
                    f"{fmt(parsed.salary_min)}–{fmt(parsed.salary_max)}{currency_suffix}"
                ).strip()
        elif parsed.salary_min is not None:
            amount = f"from {fmt(parsed.salary_min)}{currency_suffix}".strip()
        elif parsed.salary_max is not None:
            amount = f"up to {fmt(parsed.salary_max)}{currency_suffix}".strip()
        else:
            return parsed.salary_raw
        return f"{amount} · period unknown"

    period_suffix = ""
    if parsed.salary_period == "month":
        period_suffix = "/month"
    elif parsed.salary_period == "hour":
        period_suffix = "/hour"
    elif parsed.salary_period == "year":
        period_suffix = "/year"

    if parsed.salary_min is not None and parsed.salary_max is not None:
        if parsed.salary_min == parsed.salary_max:
            return f"{fmt(parsed.salary_min)}{currency_suffix}{period_suffix}".strip()
        return (
            f"{fmt(parsed.salary_min)}–{fmt(parsed.salary_max)}{currency_suffix}{period_suffix}"
        ).strip()

    if parsed.salary_min is not None:
        return f"from {fmt(parsed.salary_min)}{currency_suffix}{period_suffix}".strip()
    if parsed.salary_max is not None:
        return f"up to {fmt(parsed.salary_max)}{currency_suffix}{period_suffix}".strip()
    return None


def format_job_salary_display(
    *,
    salary: str | None = None,
    salary_raw: str | None = None,
    salary_min: float | None = None,
    salary_max: float | None = None,
    currency: str | None = None,
    salary_period: str = "unknown",
) -> str:
    """Unified formatter for API results, Telegram, and UI."""
    parsed = finalize_parsed_salary(
        salary=salary,
        salary_raw=salary_raw,
        salary_min=salary_min,
        salary_max=salary_max,
        currency=currency,
        salary_period=salary_period,
    )
    display = format_salary_display(parsed)
    if display:
        return display
    if salary and salary.strip() and not salary.strip().isdigit():
        return salary.strip()
    return "Salary not listed"


def convert_amount(
    amount: float,
    *,
    from_period: SalaryPeriod,
    to_period: SalaryPeriod,
) -> float:
    if from_period == to_period or from_period == "unknown" or to_period == "unknown":
        return amount
    monthly = amount
    if from_period == "year":
        monthly = amount / 12
    elif from_period == "hour":
        monthly = amount * 160

    if to_period == "year":
        return monthly * 12
    if to_period == "hour":
        return monthly / 160
    return monthly


def salary_meets_minimum(
    parsed: ParsedSalary,
    *,
    min_salary: float,
    filter_currency: SalaryCurrency | None,
    filter_period: SalaryPeriod,
) -> bool:
    """Return True when known salary meets or exceeds the filter."""
    if parsed.salary_min is None and parsed.salary_max is None:
        return False
    if filter_currency and parsed.currency and parsed.currency != filter_currency:
        return False

    comparable_period = filter_period if filter_period != "unknown" else "year"
    job_period = parsed.salary_period if parsed.salary_period != "unknown" else comparable_period

    def to_filter_scale(value: float | None) -> float | None:
        if value is None:
            return None
        return convert_amount(value, from_period=job_period, to_period=comparable_period)

    job_high = to_filter_scale(parsed.salary_max or parsed.salary_min)
    job_low = to_filter_scale(parsed.salary_min or parsed.salary_max)
    if job_high is None and job_low is None:
        return False
    best = job_high if job_high is not None else job_low
    return best is not None and best >= min_salary


def enrich_job_salary(job: "NormalizedJob") -> "NormalizedJob":
    """Attach normalized salary fields to a job record."""
    if job.salary_min is not None or job.salary_max is not None:
        parsed = finalize_parsed_salary(
            salary_raw=job.salary_raw or job.salary,
            salary_min=job.salary_min,
            salary_max=job.salary_max,
            currency=job.currency,
            salary_period=job.salary_period,
        )
    else:
        parsed = parse_salary(job.salary_raw or job.salary)

    display = format_salary_display(parsed) or job.salary
    return replace(
        job,
        salary=display,
        salary_raw=parsed.salary_raw or job.salary,
        salary_min=parsed.salary_min,
        salary_max=parsed.salary_max,
        currency=parsed.currency,
        salary_period=parsed.salary_period,
    )
