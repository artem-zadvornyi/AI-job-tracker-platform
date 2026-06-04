"""Client-side keyword filtering for providers without server-side search."""

from __future__ import annotations

import re


def matches_keyword(haystack: str, keyword: str | None) -> bool:
    if not keyword or not keyword.strip():
        return True
    needle = keyword.strip().lower()
    text = haystack.lower()
    if needle in text:
        return True
    tokens = [token for token in re.split(r"\W+", needle) if len(token) > 2]
    return any(token in text for token in tokens)
