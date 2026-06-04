"""Resume tailoring insights when saving applications (no LLM)."""

from __future__ import annotations

from dataclasses import dataclass

from app.services.ai_matching_service import match_job_to_resume
from app.services.resume_parser_service import extract_skills, normalize_text


@dataclass(frozen=True)
class TailoringInsights:
    match_score: int | None
    matched_skills: list[str]
    missing_skills: list[str]
    strengths: list[str]
    match_explanation: str | None
    recommendation: str | None


def _derive_strengths(
    *,
    matched: list[str],
    title: str,
    description: str,
    resume_text: str,
) -> list[str]:
    strengths: list[str] = list(matched[:6])
    title_lower = title.lower()
    desc_lower = normalize_text(description).lower()
    resume_lower = normalize_text(resume_text).lower() if resume_text else ""

    role_phrases: list[str] = []
    if "python" in title_lower or "python" in desc_lower:
        role_phrases.append("Python experience aligns with the role")
    if any(term in title_lower for term in ("backend", "api", "fastapi")):
        role_phrases.append("Backend/API focus matches your profile")
    if "senior" in title_lower and ("senior" in resume_lower or "lead" in resume_lower):
        role_phrases.append("Seniority level fits your background")
    if "remote" in desc_lower:
        role_phrases.append("Remote-friendly opportunity")

    for phrase in role_phrases:
        if phrase not in strengths and len(strengths) < 8:
            strengths.append(phrase)

    return strengths[:8]


def _build_match_explanation(
    *,
    score: int | None,
    matched: list[str],
    missing: list[str],
    recommendation: str | None,
) -> str:
    parts: list[str] = []
    if score is not None:
        parts.append(f"Overall fit score is {score}% based on your resume and this job description.")
    if matched:
        parts.append(
            f"Your profile covers key requirements including {', '.join(matched[:4])}."
        )
    if missing:
        parts.append(
            f"Gaps to address in your application: {', '.join(missing[:4])}."
        )
    if recommendation:
        parts.append(recommendation)
    return " ".join(parts) if parts else "Limited resume data — upload a resume for richer tailoring."


def build_tailoring_insights(
    *,
    title: str,
    description: str,
    tags: list[str],
    resume_skills: list[str],
    resume_text: str = "",
    preset_match_score: int | None = None,
    preset_matched: list[str] | None = None,
    preset_missing: list[str] | None = None,
    preset_recommendation: str | None = None,
) -> TailoringInsights:
    if preset_match_score is not None:
        matched = preset_matched or []
        missing = preset_missing or []
        recommendation = preset_recommendation
        score = preset_match_score
    elif resume_skills:
        match = match_job_to_resume(
            title=title,
            description=description,
            tags=tags,
            resume_skills=resume_skills,
            resume_text=resume_text,
        )
        matched = match.matched_skills
        missing = match.missing_skills
        recommendation = match.recommendation
        score = match.match_score
    else:
        job_skills = extract_skills(f"{title} {description}")
        matched = []
        missing = job_skills[:6]
        recommendation = None
        score = None

    strengths = _derive_strengths(
        matched=matched,
        title=title,
        description=description,
        resume_text=resume_text,
    )
    explanation = _build_match_explanation(
        score=score,
        matched=matched,
        missing=missing,
        recommendation=recommendation,
    )

    return TailoringInsights(
        match_score=score,
        matched_skills=matched,
        missing_skills=missing,
        strengths=strengths,
        match_explanation=explanation,
        recommendation=recommendation,
    )
