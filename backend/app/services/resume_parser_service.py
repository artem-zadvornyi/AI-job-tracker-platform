"""
Resume parsing — PDF/TXT extraction, skill detection, summary generation.
"""

from __future__ import annotations

import io
import json
import re
from html import unescape

from PyPDF2 import PdfReader

# Canonical skill names and regex patterns (case-insensitive).
SKILL_CATALOG: list[tuple[str, str]] = [
    ("Python", r"\bpython\b"),
    ("FastAPI", r"\bfastapi\b"),
    ("Django", r"\bdjango\b"),
    ("Flask", r"\bflask\b"),
    ("React", r"\breact(?:\.js|js)?\b"),
    ("Next.js", r"\bnext(?:\.js|js)?\b"),
    ("TypeScript", r"\btypescript\b|\bts\b"),
    ("JavaScript", r"\bjavascript\b|\bjs\b"),
    ("Node.js", r"\bnode(?:\.js|js)?\b"),
    ("PostgreSQL", r"\bpostgresql\b|\bpostgres\b"),
    ("SQL", r"\bsql\b"),
    ("Docker", r"\bdocker\b"),
    ("Kubernetes", r"\bkubernetes\b|\bk8s\b"),
    ("AWS", r"\baws\b|\bamazon web services\b"),
    ("GCP", r"\bgcp\b|\bgoogle cloud\b"),
    ("Azure", r"\bazure\b"),
    ("Git", r"\bgit\b"),
    ("REST API", r"\brest(?:ful)?\s+api\b|\brest\b"),
    ("GraphQL", r"\bgraphql\b"),
    ("SQLAlchemy", r"\bsqlalchemy\b"),
    ("CI/CD", r"\bci/?cd\b|\bcontinuous integration\b"),
    ("Redis", r"\bredis\b"),
    ("MongoDB", r"\bmongodb\b|\bmongo\b"),
    ("Go", r"\bgolang\b|\bgo\b"),
    ("Java", r"\bjava\b"),
    ("Ruby", r"\bruby\b|\brails\b"),
    ("Vue", r"\bvue(?:\.js|js)?\b"),
    ("Angular", r"\bangular\b"),
    ("Terraform", r"\bterraform\b"),
    ("Linux", r"\blinux\b"),
    ("Machine Learning", r"\bmachine learning\b|\bml\b"),
]


def parse_pdf_bytes(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    pages: list[str] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        pages.append(text)
    return "\n".join(pages).strip()


def parse_txt_bytes(data: bytes) -> str:
    for encoding in ("utf-8", "latin-1"):
        try:
            return data.decode(encoding).strip()
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore").strip()


def normalize_text(text: str) -> str:
    cleaned = unescape(text)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def extract_skills(text: str) -> list[str]:
    normalized = normalize_text(text).lower()
    found: list[str] = []
    seen: set[str] = set()

    for canonical, pattern in SKILL_CATALOG:
        if re.search(pattern, normalized, flags=re.IGNORECASE):
            key = canonical.lower()
            if key not in seen:
                seen.add(key)
                found.append(canonical)

    return found


def generate_summary(text: str, skills: list[str]) -> str:
    plain = normalize_text(text)
    if not plain:
        return "Resume uploaded. Add more detail to improve AI matching."

    if skills:
        skill_preview = ", ".join(skills[:6])
        extra = f" and {len(skills) - 6} more" if len(skills) > 6 else ""
        return (
            f"Professional profile highlighting {skill_preview}{extra}. "
            f"Strong alignment with software engineering and backend-focused roles."
        )

    snippet = plain[:240].strip()
    if len(plain) > 240:
        snippet += "…"
    return snippet


def skills_to_json(skills: list[str]) -> str:
    return json.dumps(skills)


def skills_from_json(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [str(item) for item in data]
    except json.JSONDecodeError:
        pass
    return []
