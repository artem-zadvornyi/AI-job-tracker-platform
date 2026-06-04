"""Tests for multi-keyword OR search and search modes."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from app.services.job_providers.base import NormalizedJob
from app.services.job_relevance import RelevanceAssessment
from app.services.job_search_service import (
    _best_assessment,
    _deduplicate,
    parse_keywords,
    resolve_search_context,
    search_jobs,
)


def _job(
    title: str,
    url: str,
    *,
    company: str = "Acme",
    location: str = "Bratislava",
    description: str | None = None,
    tags: list[str] | None = None,
) -> NormalizedJob:
    return NormalizedJob(
        id=f"test:{url}",
        title=title,
        company=company,
        location=location,
        salary=None,
        source="Test",
        url=url,
        description=description or title,
        tags=tags or ["python"],
        work_mode="remote",
        region="slovakia",
        seniority="mid",
    )


class TestParseKeywords(unittest.TestCase):
    def test_pipe_separated(self) -> None:
        result = parse_keywords(None, "Python Developer|Backend Developer")
        self.assertEqual(result, ["Python Developer", "Backend Developer"])

    def test_comma_separated(self) -> None:
        result = parse_keywords(
            None,
            "Python Developer,Backend Developer,FastAPI Developer",
        )
        self.assertEqual(
            result,
            ["Python Developer", "Backend Developer", "FastAPI Developer"],
        )

    def test_keyword_and_keywords_merged(self) -> None:
        result = parse_keywords("FastAPI", "Backend Developer")
        self.assertEqual(result[0], "FastAPI")
        self.assertIn("Backend Developer", result)


class TestSearchMode(unittest.TestCase):
    def test_slovakia_only(self) -> None:
        ctx = resolve_search_context(
            search_mode="slovakia_only",
            region="everywhere",
            work_mode="any",
        )
        self.assertEqual(ctx.strict_country, "slovakia")
        self.assertEqual(ctx.region, "everywhere")

    def test_everywhere_slovakia_priority(self) -> None:
        ctx = resolve_search_context(
            search_mode="everywhere_slovakia_priority",
            region="everywhere",
            work_mode="any",
        )
        self.assertEqual(ctx.priority_country, "slovakia")

    def test_bratislava_hybrid(self) -> None:
        ctx = resolve_search_context(
            search_mode="bratislava_hybrid",
            region="everywhere",
            work_mode="any",
        )
        self.assertEqual(ctx.location_slug, "bratislavsky-kraj")
        self.assertEqual(ctx.work_mode, "hybrid")


class TestOrKeywordAssessment(unittest.TestCase):
    def test_per_keyword_intent_not_combined(self) -> None:
        react_job = _job(
            "Senior React Developer",
            "https://example.com/react",
            description="React TypeScript frontend UI components",
            tags=["react", "typescript"],
        )
        assessment = _best_assessment(
            react_job,
            ["Python Developer", "Frontend Developer"],
        )
        self.assertIsNotNone(assessment)
        self.assertTrue(assessment.passes_gate)
        self.assertEqual(assessment.matched_keyword, "Frontend Developer")

    def test_python_or_backend_does_not_require_both(self) -> None:
        python_job = _job(
            "Python Software Engineer",
            "https://example.com/python",
            description="Python FastAPI PostgreSQL backend services",
            tags=["python", "fastapi"],
        )
        backend_job = _job(
            "Backend Engineer",
            "https://example.com/backend",
            description="Python FastAPI backend APIs and PostgreSQL databases",
            tags=["python", "fastapi", "backend"],
        )
        python_match = _best_assessment(
            python_job,
            ["Python Developer", "Backend Developer"],
        )
        backend_match = _best_assessment(
            backend_job,
            ["Python Developer", "Backend Developer"],
        )
        self.assertIsNotNone(python_match)
        self.assertIsNotNone(backend_match)
        self.assertEqual(backend_match.matched_keyword, "Backend Developer")
        self.assertNotIn("python", backend_job.title.lower())


class TestDeduplication(unittest.TestCase):
    def test_dedupe_by_url_keeps_highest_score(self) -> None:
        job = _job("Python Dev", "https://example.com/a")
        low = RelevanceAssessment(
            keyword_relevance_score=50,
            role_relevance_score=50,
            tech_relevance_score=50,
            final_relevance_score=50,
            relevance_reason="ok",
            excluded_reason=None,
            passes_gate=True,
            matched_keyword="Python Developer",
        )
        high = RelevanceAssessment(
            keyword_relevance_score=70,
            role_relevance_score=70,
            tech_relevance_score=70,
            final_relevance_score=70,
            relevance_reason="better",
            excluded_reason=None,
            passes_gate=True,
            matched_keyword="Backend Developer",
        )
        scored = [
            (55, job, low),
            (60, job, high),
        ]
        deduped = _deduplicate(scored)
        self.assertEqual(len(deduped), 1)
        self.assertEqual(deduped[0][0], 60)
        self.assertEqual(deduped[0][2].matched_keyword, "Backend Developer")


class TestOrSearchJobsIntegration(unittest.TestCase):
    @patch("app.services.job_search_service._fetch_all_sources")
    def test_multiple_keywords_return_union(self, mock_fetch) -> None:
        python_job = _job(
            "Python Developer",
            "https://example.com/python-role",
            description="Python Django REST APIs",
        )
        backend_job = _job(
            "Backend Developer",
            "https://example.com/backend-role",
            description="Python backend microservices, FastAPI, PostgreSQL",
            tags=["python", "fastapi", "backend"],
        )

        def side_effect(
            source_keys: list[str],
            keyword: str,
            *,
            location_slug: str | None,
        ) -> tuple[list[NormalizedJob], list[str], list[str]]:
            if keyword.lower().startswith("python"):
                return [python_job], ["Test"], []
            if keyword.lower().startswith("backend"):
                return [backend_job], ["Test"], []
            return [], [], []

        mock_fetch.side_effect = side_effect

        response = search_jobs(
            keywords="Python Developer,Backend Developer",
            seniority="any",
            search_mode="worldwide_remote",
            source_preset="remote",
        )

        titles = {job.title for job in response.results}
        self.assertIn("Python Developer", titles)
        self.assertIn("Backend Developer", titles)
        self.assertGreaterEqual(response.total, 2)

    @patch("app.services.job_search_service._fetch_all_sources")
    def test_single_keyword_still_works(self, mock_fetch) -> None:
        job = _job(
            "Python Engineer",
            "https://example.com/single",
            description="Python FastAPI backend",
        )
        mock_fetch.return_value = ([job], ["Test"], [])

        response = search_jobs(keyword="Python Developer", seniority="any")
        self.assertGreaterEqual(response.total, 1)
        self.assertEqual(response.results[0].title, "Python Engineer")


class TestSearchJobsEmpty(unittest.TestCase):
    def test_empty_keywords(self) -> None:
        response = search_jobs(keyword="", keywords="")
        self.assertEqual(response.total, 0)
        self.assertEqual(response.filters.keywords, [])


if __name__ == "__main__":
    unittest.main()
