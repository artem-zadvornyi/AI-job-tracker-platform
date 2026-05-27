"""
Deterministic resume ↔ job matching (local scoring, LLM-ready interface).
"""

from __future__ import annotations

import re

from app.schemas.resume import JobMatchResult
from app.services.resume_parser_service import extract_skills, normalize_text

BACKEND_ROLE_HINTS = ("backend", "api", "python", "django", "fastapi", "flask", "engineer", "developer")
FRONTEND_ROLE_HINTS = ("frontend", "react", "next.js", "vue", "angular", "ui", "ux")


def extract_job_skills(*, title: str, description: str, tags: list[str]) -> list[str]:
    combined = f"{title} {description} {' '.join(tags)}"
    return extract_skills(combined)


def match_job_to_resume(
    *,
    title: str,
    description: str,
    tags: list[str],
    resume_skills: list[str],
    resume_text: str = "",
) -> JobMatchResult:
    job_skills = extract_job_skills(title=title, description=description, tags=tags)
    resume_skill_set = {skill.lower() for skill in resume_skills}

    matched = [skill for skill in job_skills if skill.lower() in resume_skill_set]
    missing = [skill for skill in job_skills if skill.lower() not in resume_skill_set]

    # If job skill extraction is sparse, infer matches from description overlap.
    if len(job_skills) < 3:
        desc_lower = normalize_text(f"{title} {description}").lower()
        for skill in resume_skills:
            if skill.lower() in desc_lower and skill not in matched:
                matched.append(skill)
        if not job_skills:
            missing = []

    score = _compute_score(
        title=title,
        description=description,
        tags=tags,
        resume_skills=resume_skills,
        resume_text=resume_text,
        job_skills=job_skills,
        matched=matched,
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
        missing_skills=missing[:6],
        recommendation=recommendation,
    )


def _compute_score(
    *,
    title: str,
    description: str,
    tags: list[str],
    resume_skills: list[str],
    resume_text: str,
    job_skills: list[str],
    matched: list[str],
) -> int:
    if not resume_skills:
        return 0

    job_count = max(len(job_skills), 1)
    skill_ratio = len(matched) / job_count

    title_lower = title.lower()
    desc_lower = normalize_text(f"{title} {description} {' '.join(tags)}").lower()
    resume_lower = normalize_text(resume_text).lower() if resume_text else ""

    title_hits = sum(1 for skill in resume_skills if skill.lower() in title_lower)
    desc_hits = sum(1 for skill in resume_skills if skill.lower() in desc_lower)

    title_bonus = min(title_hits * 8, 24)
    desc_bonus = min(desc_hits * 2, 16)

    raw = skill_ratio * 70 + title_bonus + desc_bonus

    # Token overlap between resume and job text.
    if resume_lower:
        resume_tokens = set(re.findall(r"[a-z]{4,}", resume_lower))
        job_tokens = set(re.findall(r"[a-z]{4,}", desc_lower))
        overlap = len(resume_tokens & job_tokens)
        raw += min(overlap * 0.5, 10)

    return max(0, min(100, round(raw)))


def _build_recommendation(
    *,
    score: int,
    matched: list[str],
    missing: list[str],
    title: str,
) -> str:
    title_lower = title.lower()
    is_backend = any(hint in title_lower for hint in BACKEND_ROLE_HINTS)
    is_frontend = any(hint in title_lower for hint in FRONTEND_ROLE_HINTS)

    if score >= 80:
        if is_backend:
            return "Strong backend match"
        if is_frontend:
            return "Strong frontend match"
        return "Strong match for your profile"

    if score >= 50:
        if missing:
            preview = ", ".join(missing[:2])
            return f"Good fit but missing {preview}"
        return "Good fit with moderate skill overlap"

    if missing:
        preview = ", ".join(missing[:2])
        if is_frontend and not is_backend:
            return f"Frontend-heavy role with limited backend overlap — consider {preview}"
        return f"Limited overlap — strengthen {preview}"

    return "Low overlap with your current resume skills"
