"""Normalize job URLs and company names for user-scoped matching."""

from __future__ import annotations

import re
import unicodedata


def normalize_job_url(url: str) -> str:
    """Canonical URL key: lowercase, no trailing slash."""
    return url.strip().rstrip("/").lower()


def normalize_company_name(company: str) -> str:
    """Canonical company key for blacklist / dedupe."""
    text = company.strip().lower()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^\w\s&+.-]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text
