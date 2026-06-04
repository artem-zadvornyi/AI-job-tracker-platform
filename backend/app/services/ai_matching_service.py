"""
Deterministic resume ↔ job matching (proportional required-skill scoring).
"""

from __future__ import annotations

import re

from app.schemas.resume import JobMatchResult
from app.services.resume_parser_service import normalize_text

REQUIRED_SKILL_CATALOG: list[tuple[str, str]] = [
    ("Python", r"\bpython\b"),
    ("FastAPI", r"\bfastapi\b"),
    ("Django", r"\bdjango\b"),
    ("Flask", r"\bflask\b"),
    ("PostgreSQL", r"\bpostgresql\b|\bpostgres\b"),
    ("SQL", r"\bsql\b"),
    ("Docker", r"\bdocker\b"),
    ("Kubernetes", r"\bkubernetes\b|\bk8s\b"),
    ("AWS", r"\baws\b|\bamazon web services\b"),
    ("GCP", r"\bgcp\b|\bgoogle cloud\b"),
    ("Azure", r"\bazure\b"),
    ("Git", r"\bgit\b"),
    ("REST API", r"\brest(?:ful)?\s+api\b|\brest\b"),
    ("JavaScript", r"\bjavascript\b|\bjs\b"),
    ("TypeScript", r"\btypescript\b|\bts\b"),
    ("React", r"\breact(?:\.js|js)?\b"),
    ("Next.js", r"\bnext(?:\.js|js)?\b"),
]

_CANONICAL_BY_LOWER = {name.lower(): name for name, _ in REQUIRED_SKILL_CATALOG}

SENIORITY_MODIFIERS: dict[str, int] = {
    "junior": 10,
    "mid": 0,
    "senior": -25,
    "lead": -35,
    "principal": -45,
}

SENIOR_MARKERS = ("senior", "sr.", "sr ", "seniority")
LEAD_MARKERS = ("lead", "architect", "distinguished")
PRINCIPAL_MARKERS = ("principal", "staff engineer", "staff software", "staff ")
JUNIOR_MARKERS = ("junior", "jr.", "entry", "intern", "graduate", "trainee")


def extract_required_job_skills(
    *,
    title: str,
    description: str,
    tags: list[str] | None = None,
) -> list[str]:
    """Extract normalized required skills from job title, tags, and description."""
    tag_text = " ".join(tags or [])
    combined = normalize_text(f"{title} {tag_text} {description}").lower()
    found: list[str] = []
    seen: set[str] = set()

    for canonical, pattern in REQUIRED_SKILL_CATALOG:
        if re.search(pattern, combined, flags=re.IGNORECASE):
            key = canonical.lower()
            if key not in seen:
                seen.add(key)
                found.append(canonical)

    return found


def extract_job_skills(*, title: str, description: str, tags: list[str]) -> list[str]:
    """Backward-compatible alias for required-skill extraction."""
    return extract_required_job_skills(title=title, description=description, tags=tags)


def _title_seniority_level(title: str) -> str:
    title_lower = title.lower()
    if any(marker in title_lower for marker in PRINCIPAL_MARKERS) or re.search(
        r"\bstaff\b", title_lower
    ):
        return "principal"
    if any(marker in title_lower for marker in LEAD_MARKERS):
        return "lead"
    if any(marker in title_lower for marker in SENIOR_MARKERS):
        return "senior"
    if any(marker in title_lower for marker in JUNIOR_MARKERS):
        return "junior"
    return "mid"


def _resume_has_senior_signals(resume_text: str, resume_skills: list[str]) -> bool:
    haystack = f"{resume_text} {' '.join(resume_skills)}".lower()
    return any(
        marker in haystack
        for marker in ("senior", "lead", "principal", "staff engineer", "architect")
    )


def _normalize_resume_skill_set(resume_skills: list[str]) -> set[str]:
    normalized: set[str] = set()
    for skill in resume_skills:
        key = skill.strip().lower()
        if key in _CANONICAL_BY_LOWER:
            normalized.add(key)
            continue
        for canonical, pattern in REQUIRED_SKILL_CATALOG:
            if re.search(pattern, key, flags=re.IGNORECASE):
                normalized.add(canonical.lower())
                break
    return normalized


def match_job_to_resume(
    *,
    title: str,
    description: str,
    tags: list[str],
    resume_skills: list[str],
    resume_text: str = "",
) -> JobMatchResult:
    required_skills = extract_required_job_skills(
        title=title,
        description=description,
        tags=tags,
    )
    resume_skill_set = _normalize_resume_skill_set(resume_skills)

    matched = [skill for skill in required_skills if skill.lower() in resume_skill_set]
    missing = [skill for skill in required_skills if skill.lower() not in resume_skill_set]

    score, explanation = _compute_match(
        title=title,
        required_skills=required_skills,
        matched=matched,
        resume_skills=resume_skills,
        resume_text=resume_text,
    )

    recommendation = _build_recommendation(
        score=score,
        matched=matched,
        missing=missing,
        title=title,
    )

    return JobMatchResult(
        match_score=score,
        matched_skills=matched[:8],
        missing_skills=missing[:8],
        skills_total=len(required_skills),
        skills_matched_count=len(matched),
        recommendation=recommendation,
        score_explanation=explanation,
    )


def _compute_match(
    *,
    title: str,
    required_skills: list[str],
    matched: list[str],
    resume_skills: list[str],
    resume_text: str,
) -> tuple[int, str]:
    if not resume_skills:
        return 0, "No resume skills available for matching."

    total = len(required_skills)
    if total == 0:
        return 0, "No required skills identified in job posting."

    matched_count = len(matched)
    base = (matched_count / total) * 100

    seniority = _title_seniority_level(title)
    modifier = SENIORITY_MODIFIERS.get(seniority, 0)
    score = base + modifier

    notes: list[str] = [
        f"Matched {matched_count} of {total} required skills.",
    ]
    if modifier > 0:
        notes.append(f"{seniority.title()} role bonus applied (+{modifier}).")
    elif modifier < 0:
        notes.append(f"{seniority.title()} role penalty applied ({modifier}).")

    has_senior_signals = _resume_has_senior_signals(resume_text, resume_skills)
    caps_applied: list[str] = []

    if matched_count <= 1:
        if score > 60:
            caps_applied.append("single-skill cap (max 60%)")
        score = min(score, 60)
    elif matched_count == 2:
        if score > 75:
            caps_applied.append("two-skill cap (max 75%)")
        score = min(score, 75)

    if seniority == "senior" and not has_senior_signals:
        if score > 70:
            caps_applied.append("senior role without senior resume signals (max 70%)")
        score = min(score, 70)

    if seniority in {"lead", "principal"}:
        if score > 65:
            caps_applied.append("lead/principal role cap (max 65%)")
        score = min(score, 65)

    if caps_applied:
        notes.append(" ".join(caps_applied).capitalize() + ".")

    score = max(0, min(100, round(score)))
    return score, " ".join(notes)


def _build_recommendation(
    *,
    score: int,
    matched: list[str],
    missing: list[str],
    title: str,
) -> str:
    title_lower = title.lower()
    is_backend = any(
        hint in title_lower for hint in ("backend", "python", "api", "fastapi", "django")
    )
    is_frontend = any(
        hint in title_lower for hint in ("frontend", "react", "next.js", "typescript")
    )

    if score >= 80:
        if is_backend:
            return "Strong backend match"
        if is_frontend:
            return "Strong frontend match"
        return "Strong match for your profile"

    if score >= 50:
        if missing:
            preview = ", ".join(missing[:3])
            return f"Good fit but missing {preview}"
        return "Good fit with moderate skill overlap"

    if missing:
        preview = ", ".join(missing[:3])
        if is_frontend and not is_backend:
            return f"Frontend-heavy role with limited overlap — consider {preview}"
        return f"Limited overlap — strengthen {preview}"

    return "Low overlap with your current resume skills"
