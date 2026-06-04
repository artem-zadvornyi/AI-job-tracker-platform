"""
Relevance gate smoke tests — run with: python -m unittest tests.test_job_relevance
"""

from __future__ import annotations

import unittest

from app.services.job_providers.base import NormalizedJob
from app.services.job_relevance import (
    QueryIntent,
    assess_job_relevance,
    detect_query_intent,
    get_fallback_keywords,
)


def _job(title: str, description: str = "", tags: list[str] | None = None) -> NormalizedJob:
    return NormalizedJob(
        id=f"test:{title}",
        title=title,
        company="Test Co",
        location="Remote",
        salary=None,
        source="Test",
        url=f"https://example.com/jobs/{title.replace(' ', '-').lower()}",
        description=description,
        tags=tags or [],
        work_mode="remote",
        region="worldwide",
        seniority="unknown",
    )


class TestQueryIntent(unittest.TestCase):
    def test_python_developer_intent(self) -> None:
        self.assertEqual(
            detect_query_intent("Python developer"),
            QueryIntent.PYTHON_BACKEND,
        )

    def test_frontend_intent(self) -> None:
        self.assertEqual(
            detect_query_intent("Frontend developer"),
            QueryIntent.FRONTEND,
        )

    def test_fullstack_intent(self) -> None:
        self.assertEqual(
            detect_query_intent("Fullstack developer"),
            QueryIntent.FULLSTACK,
        )


class TestPythonDeveloperRelevance(unittest.TestCase):
    def setUp(self) -> None:
        self.keyword = "Python developer"
        self.intent = QueryIntent.PYTHON_BACKEND

    def test_excludes_ios_developer(self) -> None:
        assessment = assess_job_relevance(
            _job("iOS Developer"),
            self.keyword,
            self.intent,
        )
        self.assertFalse(assessment.passes_gate)
        self.assertIsNotNone(assessment.excluded_reason)

    def test_excludes_senior_devops_engineer(self) -> None:
        assessment = assess_job_relevance(
            _job("Senior DevOps Engineer"),
            self.keyword,
            self.intent,
        )
        self.assertFalse(assessment.passes_gate)

    def test_accepts_python_backend_engineer(self) -> None:
        assessment = assess_job_relevance(
            _job("Python Backend Engineer"),
            self.keyword,
            self.intent,
        )
        self.assertTrue(assessment.passes_gate)
        self.assertGreaterEqual(assessment.final_relevance_score, 45)

    def test_accepts_fastapi_role(self) -> None:
        assessment = assess_job_relevance(
            _job("Senior FastAPI Engineer", tags=["python", "fastapi"]),
            self.keyword,
            self.intent,
        )
        self.assertTrue(assessment.passes_gate)

    def test_rejects_generic_api_only_description(self) -> None:
        assessment = assess_job_relevance(
            _job(
                "Solutions Specialist",
                description="Work with APIs and backend services in the cloud.",
            ),
            self.keyword,
            self.intent,
        )
        self.assertFalse(assessment.passes_gate)

    def test_excludes_frontend_developer_without_python(self) -> None:
        assessment = assess_job_relevance(
            _job("Frontend Developer", description="React, TypeScript, and CSS."),
            self.keyword,
            self.intent,
        )
        self.assertFalse(assessment.passes_gate)

    def test_excludes_react_developer_without_python(self) -> None:
        assessment = assess_job_relevance(
            _job("React Developer"),
            self.keyword,
            self.intent,
        )
        self.assertFalse(assessment.passes_gate)

    def test_allows_react_developer_with_python_stack(self) -> None:
        assessment = assess_job_relevance(
            _job(
                "React Developer",
                description="FastAPI backend and Python services.",
            ),
            self.keyword,
            self.intent,
        )
        self.assertTrue(assessment.passes_gate)

    def test_excludes_ai_trainer_with_python(self) -> None:
        assessment = assess_job_relevance(
            _job("3D Modeling & Python Specialist Freelance AI Trainer Project"),
            self.keyword,
            self.intent,
        )
        self.assertFalse(assessment.passes_gate)

    def test_excludes_backend_without_python_signals(self) -> None:
        assessment = assess_job_relevance(
            _job("Senior Software Engineer Backend", description="Java and Kubernetes."),
            self.keyword,
            self.intent,
        )
        self.assertFalse(assessment.passes_gate)

    def test_accepts_fullstack_with_python(self) -> None:
        assessment = assess_job_relevance(
            _job("Full Stack Engineer", description="Python, Django, and React."),
            self.keyword,
            self.intent,
        )
        self.assertTrue(assessment.passes_gate)


class TestFrontendDeveloperRelevance(unittest.TestCase):
    def test_allows_react_developer(self) -> None:
        assessment = assess_job_relevance(
            _job("React Developer"),
            "Frontend developer",
            QueryIntent.FRONTEND,
        )
        self.assertTrue(assessment.passes_gate)

    def test_excludes_python_only_backend(self) -> None:
        assessment = assess_job_relevance(
            _job("Python Backend Engineer"),
            "Frontend developer",
            QueryIntent.FRONTEND,
        )
        self.assertFalse(assessment.passes_gate)


class TestFullstackDeveloperRelevance(unittest.TestCase):
    def test_allows_react_and_backend_signals(self) -> None:
        assessment = assess_job_relevance(
            _job("Fullstack Engineer — React & Python"),
            "Fullstack developer",
            QueryIntent.FULLSTACK,
        )
        self.assertTrue(assessment.passes_gate)


class TestFallbackKeywords(unittest.TestCase):
    def test_python_fallback_is_focused(self) -> None:
        fallbacks = get_fallback_keywords("Python developer", QueryIntent.PYTHON_BACKEND)
        self.assertIn("Python", fallbacks)
        self.assertIn("FastAPI", fallbacks)
        self.assertNotIn("Software engineer", fallbacks)


if __name__ == "__main__":
    unittest.main()
