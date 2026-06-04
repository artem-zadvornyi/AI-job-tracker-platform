"""
Profesia.sk search term expansion — English role titles to Slovak + slug variants.
"""

from __future__ import annotations

import re

# English keyword (lowercase) -> extra Profesia search_anywhere terms.
_ENGLISH_EXPANSIONS: dict[str, tuple[str, ...]] = {
    "python developer": (
        "python",
        "python developer",
        "backend developer",
        "programátor python",
        "python programátor",
        "backend programátor",
        "vývojár python",
        "junior python",
    ),
    "backend developer": (
        "backend",
        "backend developer",
        "backend programátor",
        "vývojár backend",
        "python developer",
    ),
    "fastapi developer": (
        "fastapi",
        "python",
        "python developer",
        "backend developer",
        "programátor python",
    ),
    "python": (
        "python",
        "python developer",
        "programátor python",
        "junior python",
    ),
    "backend": (
        "backend",
        "backend developer",
        "backend programátor",
    ),
}

_DEFAULT_IT_TERMS = (
    "python",
    "developer",
    "programátor",
    "vývojár",
)


def expand_profesia_search_terms(keyword: str) -> list[str]:
    """Return ordered unique search_anywhere terms for a user keyword."""
    raw = keyword.strip()
    if not raw:
        return []

    lowered = re.sub(r"\s+", " ", raw.lower())
    seen: set[str] = set()
    ordered: list[str] = []

    def add(term: str) -> None:
        t = term.strip()
        if not t:
            return
        key = t.lower()
        if key in seen:
            return
        seen.add(key)
        ordered.append(t)

    add(raw)
    if lowered in _ENGLISH_EXPANSIONS:
        for term in _ENGLISH_EXPANSIONS[lowered]:
            add(term)
    else:
        for term in _DEFAULT_IT_TERMS:
            if term in lowered or lowered in term:
                add(term)
        slug = re.sub(r"[^\w\s-]", "", lowered)
        slug = re.sub(r"[\s_]+", " ", slug).strip()
        if slug and slug != lowered:
            add(slug)

    return ordered[:10]
