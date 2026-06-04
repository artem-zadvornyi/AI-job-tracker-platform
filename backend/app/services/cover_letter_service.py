"""Deterministic cover letter drafts from resume + job (no external LLM)."""

from __future__ import annotations

from dataclasses import dataclass

from app.services.resume_parser_service import normalize_text


@dataclass(frozen=True)
class CoverLetterDraft:
    short: str
    full: str


def _first_paragraph(resume_text: str, company: str, role: str) -> str:
    intro = (
        f"I am writing to express my interest in the {role} position at {company}. "
    )
    if resume_text:
        snippet = normalize_text(resume_text)[:280].strip()
        if len(snippet) > 40:
            return intro + f"My background includes: {snippet}…"
    return intro + "I believe my experience is a strong match for this role."


def generate_cover_letter(
    *,
    company: str,
    role: str,
    description: str,
    resume_text: str,
    matched_skills: list[str],
    missing_skills: list[str],
    strengths: list[str],
) -> CoverLetterDraft:
    matched_line = ", ".join(matched_skills[:5]) if matched_skills else "relevant technologies from your stack"
    strength_line = strengths[0] if strengths else f"Hands-on experience with {matched_line}"

    short = (
        f"Dear Hiring Team at {company},\n\n"
        f"I am excited to apply for the {role} role. {strength_line}. "
        f"I would welcome the opportunity to contribute to your team.\n\n"
        f"Best regards"
    )

    body_skills = (
        f"In my recent work I have applied skills such as {matched_line}, which map closely "
        f"to your requirements."
        if matched_skills
        else "My experience aligns well with the responsibilities described in your posting."
    )

    gap_paragraph = ""
    if missing_skills:
        gap_paragraph = (
            f"\n\nI am actively strengthening {missing_skills[0]}"
            f"{'' if len(missing_skills) == 1 else ' and related tools'}"
            f" and am confident I can ramp up quickly in your environment."
        )

    job_excerpt = normalize_text(description)[:400].strip()
    context = f"\n\nRegarding your role focus: {job_excerpt}…" if job_excerpt else ""

    full = (
        f"Dear Hiring Team at {company},\n\n"
        f"{_first_paragraph(resume_text, company, role)}\n\n"
        f"{body_skills}"
        f"{gap_paragraph}"
        f"{context}\n\n"
        f"I would appreciate the chance to discuss how I can add value to {company}.\n\n"
        f"Best regards"
    )

    return CoverLetterDraft(short=short.strip(), full=full.strip())
