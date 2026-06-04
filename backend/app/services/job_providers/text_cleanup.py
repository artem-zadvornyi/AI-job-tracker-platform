"""
Normalize job description HTML into plain preview text.
"""

from __future__ import annotations

import re
from html import unescape

_SCRIPT_STYLE_RE = re.compile(
    r"<(script|style)\b[^>]*>.*?</\1>",
    flags=re.IGNORECASE | re.DOTALL,
)
_BR_RE = re.compile(r"<br\s*/?>", flags=re.IGNORECASE)
_BLOCK_END_RE = re.compile(
    r"</(?:p|div|li|ul|ol|h[1-6]|tr|td|th|section|article|blockquote|pre)>",
    flags=re.IGNORECASE,
)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def clean_html_text(text: str) -> str:
    """Strip tags, decode entities, and normalize whitespace."""
    if not text:
        return ""

    cleaned = text.strip()
    cleaned = _SCRIPT_STYLE_RE.sub(" ", cleaned)
    cleaned = unescape(cleaned)
    cleaned = _BR_RE.sub(" ", cleaned)
    cleaned = _BLOCK_END_RE.sub(" ", cleaned)
    cleaned = _TAG_RE.sub(" ", cleaned)
    cleaned = unescape(cleaned)
    cleaned = cleaned.replace("\xa0", " ").replace("\u200b", " ")
    cleaned = _WS_RE.sub(" ", cleaned).strip()
    return cleaned


def short_description(text: str, limit: int = 280) -> str:
    """Plain-text preview safe for API responses and UI cards."""
    plain = clean_html_text(text)
    if len(plain) <= limit:
        return plain
    truncated = plain[:limit].rstrip()
    if " " in truncated:
        truncated = truncated.rsplit(" ", 1)[0]
    return truncated + "…"
