"""Tests for search pipeline filter statistics."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from app.services.job_providers.base import NormalizedJob
from app.services.job_relevance import RelevanceAssessment
from app.services.job_search_service import _gate_and_score_jobs, resolve_search_context
from app.services.job_search_service import SalaryFilterConfig
from app.services.search_pipeline_stats import PipelineFilterStats


def _job(url: str, *, location: str = "Bratislava", region: str = "slovakia") -> NormalizedJob:
    return NormalizedJob(
        id=f"t:{url}",
        title="Python Developer",
        company="Acme",
        location=location,
        salary=None,
        source="Test",
        url=url,
        description="Python FastAPI backend developer",
        tags=["python", "fastapi"],
        work_mode="remote",
        region=region,
        seniority="mid",
    )


class TestGatePipelineStats(unittest.TestCase):
    def test_counts_country_and_relevance_removals(self) -> None:
        sk = _job("https://example.com/sk")
        usa = _job(
            "https://example.com/usa",
            location="New York, USA",
            region="usa",
        )
        ctx = resolve_search_context(
            search_mode="slovakia_only",
            region="everywhere",
            work_mode="any",
        )
        config = SalaryFilterConfig(None, "any", "any", True)
        scored, stats = _gate_and_score_jobs(
            [sk, usa],
            keywords=["Python Developer"],
            context=ctx,
            seniority="any",
            salary_filter=config,
            search_mode="slovakia_only",
        )
        self.assertEqual(len(scored), 1)
        self.assertEqual(stats.removed_country_search_mode, 1)
        self.assertGreaterEqual(stats.passed_gate, 1)

    @patch("app.services.job_search_service.get_fallback_keywords", return_value=[])
    @patch("app.services.job_search_service._parse_sources", return_value=["remotive"])
    @patch("app.services.job_search_service._fetch_all_sources")
    @patch("app.services.job_search_service._deduplicate")
    def test_search_includes_pipeline_filter_stats(
        self,
        mock_dedupe,
        mock_fetch,
        mock_parse_sources,
        mock_fallbacks,
    ) -> None:
        from app.services.job_search_service import search_jobs

        job = _job("https://example.com/1")
        assessment = RelevanceAssessment(
            keyword_relevance_score=80,
            role_relevance_score=80,
            tech_relevance_score=80,
            final_relevance_score=80,
            relevance_reason="python",
            excluded_reason=None,
            passes_gate=True,
        )
        extra = _job("https://example.com/2")
        mock_fetch.return_value = ([job, extra], ["Remotive"], [])
        mock_dedupe.side_effect = lambda scored: scored[:1]

        response = search_jobs(keywords="Python Developer", sources="remotive")
        assert response.diagnostics is not None
        pipe = response.diagnostics.pipeline_filter_stats
        self.assertEqual(pipe.raw_jobs_fetched, 2)
        self.assertEqual(pipe.results_shown, 1)
        self.assertGreaterEqual(pipe.removed_as_duplicates, 0)


class TestPipelineStatsMerge(unittest.TestCase):
    def test_merge_sums_removals(self) -> None:
        left = PipelineFilterStats(removed_relevance=3, passed_gate=2)
        right = PipelineFilterStats(removed_relevance=5, passed_gate=4)
        merged = left.merge(right)
        self.assertEqual(merged.removed_relevance, 8)


if __name__ == "__main__":
    unittest.main()
