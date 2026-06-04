"""Proportional required-skill match scoring tests."""

from __future__ import annotations

import unittest

from app.services.ai_matching_service import (
    extract_required_job_skills,
    match_job_to_resume,
)


class TestRequiredSkillExtraction(unittest.TestCase):
    def test_extracts_from_title_tags_and_description(self) -> None:
        skills = extract_required_job_skills(
            title="Senior Python Engineer",
            tags=["FastAPI", "Docker"],
            description="PostgreSQL and Git experience required.",
        )
        self.assertEqual(
            set(skills),
            {"Python", "FastAPI", "Docker", "PostgreSQL", "Git"},
        )

    def test_normalizes_canonical_names(self) -> None:
        skills = extract_required_job_skills(
            title="Backend Developer",
            tags=[],
            description="postgres, k8s, aws, rest api, nextjs",
        )
        self.assertIn("PostgreSQL", skills)
        self.assertIn("Kubernetes", skills)
        self.assertIn("AWS", skills)
        self.assertIn("REST API", skills)
        self.assertIn("Next.js", skills)


class TestProportionalMatchScoring(unittest.TestCase):
    def test_python_only_resume_not_high_on_senior_backend(self) -> None:
        result = match_job_to_resume(
            title="Senior Python Engineer",
            description=(
                "Python FastAPI PostgreSQL Docker SQL required. "
                "Build scalable backend services."
            ),
            tags=["Python", "FastAPI", "Docker", "PostgreSQL"],
            resume_skills=["Python"],
            resume_text="Mid-level Python developer.",
        )
        self.assertLess(result.match_score, 70)
        self.assertLessEqual(result.match_score, 60)
        self.assertEqual(result.matched_skills, ["Python"])
        self.assertEqual(result.skills_matched_count, 1)
        self.assertGreaterEqual(result.skills_total, 2)
        self.assertIn("FastAPI", result.missing_skills)
        self.assertIn("Matched 1 of", result.score_explanation)

    def test_proportional_two_of_five(self) -> None:
        result = match_job_to_resume(
            title="Python Backend Engineer",
            description="Python FastAPI PostgreSQL Docker Git",
            tags=["Python", "FastAPI"],
            resume_skills=["Python", "Git"],
            resume_text="Backend developer.",
        )
        required = extract_required_job_skills(
            title="Python Backend Engineer",
            description="Python FastAPI PostgreSQL Docker Git",
            tags=["Python", "FastAPI"],
        )
        total = len(required)
        self.assertGreaterEqual(total, 4)
        self.assertEqual(len(result.matched_skills), 2)
        expected_base = (2 / total) * 100
        self.assertLessEqual(result.match_score, 75)
        self.assertGreaterEqual(result.match_score, 0)
        self.assertLessEqual(result.match_score, round(expected_base) + 1)
        self.assertIn(f"Matched 2 of {total}", result.score_explanation)

    def test_single_skill_cap(self) -> None:
        result = match_job_to_resume(
            title="Mid Python Developer",
            description="Python FastAPI PostgreSQL Docker",
            tags=["Python"],
            resume_skills=["Python"],
            resume_text="Developer with Python.",
        )
        self.assertLessEqual(result.match_score, 60)

    def test_two_skill_cap(self) -> None:
        result = match_job_to_resume(
            title="Mid Python Developer",
            description="Python FastAPI PostgreSQL Docker SQL",
            tags=["Python", "FastAPI", "PostgreSQL"],
            resume_skills=["Python", "Git"],
            resume_text="Developer.",
        )
        self.assertLessEqual(result.match_score, 75)

    def test_senior_without_senior_resume_capped_at_70(self) -> None:
        result = match_job_to_resume(
            title="Senior Python Engineer",
            description="Python FastAPI PostgreSQL Docker Git REST API",
            tags=["Python", "FastAPI", "PostgreSQL", "Docker"],
            resume_skills=["Python", "FastAPI", "Git", "REST API"],
            resume_text="Mid-level Python developer. 3 years experience.",
        )
        self.assertLessEqual(result.match_score, 70)

    def test_lead_role_capped_at_65(self) -> None:
        result = match_job_to_resume(
            title="Lead Python Engineer",
            description="Python FastAPI PostgreSQL Docker Git",
            tags=["Python", "FastAPI", "PostgreSQL", "Docker", "Git"],
            resume_skills=["Python", "FastAPI", "PostgreSQL", "Docker", "Git"],
            resume_text="Staff engineer with 10 years experience.",
        )
        self.assertLessEqual(result.match_score, 65)
        self.assertIn("Lead", result.score_explanation)

    def test_junior_role_bonus(self) -> None:
        junior = match_job_to_resume(
            title="Junior Python Developer",
            description="Python Git REST API SQL",
            tags=["Python", "Git"],
            resume_skills=["Python", "FastAPI", "Git", "REST API", "SQL"],
            resume_text="Bootcamp graduate.",
        )
        senior = match_job_to_resume(
            title="Senior Python Developer",
            description="Python Git REST API SQL",
            tags=["Python", "Git"],
            resume_skills=["Python", "FastAPI", "Git", "REST API", "SQL"],
            resume_text="Bootcamp graduate.",
        )
        self.assertGreater(junior.match_score, senior.match_score)
        self.assertIn("Junior", junior.score_explanation)

    def test_principal_penalty_stronger_than_lead(self) -> None:
        lead = match_job_to_resume(
            title="Lead Python Engineer",
            description="Python FastAPI PostgreSQL",
            tags=["Python", "FastAPI", "PostgreSQL"],
            resume_skills=["Python", "FastAPI", "PostgreSQL"],
            resume_text="Senior engineer.",
        )
        principal = match_job_to_resume(
            title="Principal Python Engineer",
            description="Python FastAPI PostgreSQL",
            tags=["Python", "FastAPI", "PostgreSQL"],
            resume_skills=["Python", "FastAPI", "PostgreSQL"],
            resume_text="Senior engineer.",
        )
        self.assertLess(principal.match_score, lead.match_score)

    def test_full_match_can_score_high_on_mid_role(self) -> None:
        result = match_job_to_resume(
            title="Python Backend Engineer",
            description="Python FastAPI PostgreSQL Docker Git REST API",
            tags=["Python", "FastAPI"],
            resume_skills=[
                "Python",
                "FastAPI",
                "PostgreSQL",
                "Docker",
                "Git",
                "REST API",
            ],
            resume_text="Backend engineer.",
        )
        self.assertGreaterEqual(result.match_score, 80)
        self.assertGreaterEqual(len(result.matched_skills), 4)

    def test_no_inflated_score_with_one_of_many(self) -> None:
        result = match_job_to_resume(
            title="Senior Backend Engineer",
            description=(
                "Python FastAPI Django Flask PostgreSQL SQL Docker "
                "Kubernetes AWS GCP Azure"
            ),
            tags=[],
            resume_skills=["Python"],
            resume_text="Python only.",
        )
        self.assertLess(result.match_score, 90)


if __name__ == "__main__":
    unittest.main()
