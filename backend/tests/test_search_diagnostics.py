"""Tests for search diagnostics, provider health, and result cap."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from app.services.job_providers.base import NormalizedJob
from app.services.job_relevance import RelevanceAssessment
from app.services.country_targeting import build_country_distribution, top_slovakia_jobs_before_ranking
from app.services.job_search_service import MAX_RESULTS, _fetch_provider, search_jobs
from app.services.provider_diagnostics import (
    ProviderFetchOutcome,
    aggregate_fetch_outcomes,
    build_provider_country_diagnostics,
    health_label,
)
from app.services.search_pipeline_stats import PipelineFilterStats


def _sample_job(source: str, url: str, title: str = "Python Developer") -> NormalizedJob:
    return NormalizedJob(
        id=f"{source}:{url}",
        title=title,
        company="Acme",
        location="Remote",
        salary=None,
        source=source,
        url=url,
        description="Build APIs with Python and FastAPI.",
        tags=["python", "backend"],
        work_mode="remote",
        region="worldwide",
        seniority="mid",
    )


class TestProviderDiagnostics(unittest.TestCase):
    def test_aggregate_errors_once_per_provider(self) -> None:
        outcomes = [
            ProviderFetchOutcome(
                key="eu_startup_jobs",
                display_name="EU Startup Jobs",
                status="http_error",
                message="404",
            ),
            ProviderFetchOutcome(
                key="eu_startup_jobs",
                display_name="EU Startup Jobs",
                status="disabled",
                message="404",
            ),
        ]
        errors, stats = aggregate_fetch_outcomes(outcomes)
        self.assertEqual(len(errors), 1)
        self.assertIn("EU Startup Jobs", errors[0])
        self.assertIn("404", errors[0])
        self.assertIn("EU Startup Jobs", stats)

    def test_health_labels(self) -> None:
        self.assertEqual(health_label("success"), "ok")
        self.assertEqual(health_label("blocked", "blocked"), "blocked")
        self.assertEqual(health_label("http_error", "404"), "404")

    @patch("app.services.job_search_service.get_fallback_keywords", return_value=[])
    @patch("app.services.job_search_service._parse_sources", return_value=["remotive"])
    @patch("app.services.job_search_service._fetch_all_sources")
    @patch("app.services.job_search_service._gate_and_score_jobs")
    @patch("app.services.job_search_service._deduplicate")
    def test_search_response_includes_diagnostics(
        self,
        mock_dedupe,
        mock_gate,
        mock_fetch,
        mock_parse_sources,
        mock_fallbacks,
    ) -> None:
        job = _sample_job("Remotive", "https://example.com/job/1")
        assessment = RelevanceAssessment(
            keyword_relevance_score=80,
            role_relevance_score=80,
            tech_relevance_score=80,
            final_relevance_score=80,
            relevance_reason="python match",
            excluded_reason=None,
            passes_gate=True,
        )
        mock_fetch.return_value = (
            [job],
            ["Remotive"],
            [
                ProviderFetchOutcome(
                    key="remotive",
                    display_name="Remotive",
                    jobs=[job],
                    status="success",
                )
            ],
        )
        mock_gate.return_value = ([(90, job, assessment)], PipelineFilterStats())
        mock_dedupe.return_value = [(90, job, assessment)]

        response = search_jobs(keywords="Python Developer", sources="remotive")
        self.assertIsNotNone(response.diagnostics)
        assert response.diagnostics is not None
        self.assertEqual(response.diagnostics.providers_active, 1)
        self.assertEqual(response.diagnostics.raw_jobs_fetched, 1)
        self.assertEqual(response.diagnostics.results_shown, 1)
        self.assertIn("Remotive", response.diagnostics.provider_health)
        self.assertEqual(response.diagnostics.pipeline_filter_stats.raw_jobs_fetched, 1)
        self.assertEqual(response.diagnostics.pipeline_filter_stats.results_shown, 1)


class TestProviderCountryDiagnostics(unittest.TestCase):
    def test_per_provider_country_counts(self) -> None:
        sk_job = NormalizedJob(
            id="sk",
            title="Dev",
            company="Co",
            location="Bratislava",
            salary=None,
            source="Profesia",
            url="https://example.com/sk",
            description="x",
            region="slovakia",
        )
        pl_job = NormalizedJob(
            id="pl",
            title="Dev",
            company="Co",
            location="Warsaw, Poland",
            salary=None,
            source="JustJoinIT",
            url="https://example.com/pl",
            description="x",
            region="poland",
        )
        outcomes = [
            ProviderFetchOutcome(
                key="profesia",
                display_name="Profesia",
                jobs=[sk_job] * 45 + [pl_job] * 5,
                status="success",
            ),
            ProviderFetchOutcome(
                key="justjoinit",
                display_name="JustJoinIT",
                jobs=[pl_job] * 79 + [sk_job],
                status="success",
            ),
        ]
        rows = build_provider_country_diagnostics(outcomes)
        by_name = {row.provider: row for row in rows}
        self.assertEqual(by_name["Profesia"].jobs_fetched, 50)
        self.assertEqual(by_name["Profesia"].slovakia, 45)
        self.assertEqual(by_name["JustJoinIT"].jobs_fetched, 80)
        self.assertEqual(by_name["JustJoinIT"].slovakia, 1)
        self.assertEqual(by_name["JustJoinIT"].poland, 79)

    @patch("app.services.job_search_service.get_fallback_keywords", return_value=[])
    @patch("app.services.job_search_service._parse_sources", return_value=["profesia"])
    @patch("app.services.job_search_service._fetch_all_sources")
    @patch("app.services.job_search_service._gate_and_score_jobs")
    @patch("app.services.job_search_service._deduplicate")
    def test_search_includes_provider_country_diagnostics(
        self,
        mock_dedupe,
        mock_gate,
        mock_fetch,
        mock_parse_sources,
        mock_fallbacks,
    ) -> None:
        sk_job = NormalizedJob(
            id="sk",
            title="Python Bratislava",
            company="Acme",
            location="Bratislava, Slovakia",
            salary=None,
            source="Profesia",
            url="https://example.com/sk",
            description="Python FastAPI backend",
            region="slovakia",
        )
        assessment = RelevanceAssessment(
            keyword_relevance_score=70,
            role_relevance_score=70,
            tech_relevance_score=70,
            final_relevance_score=70,
            relevance_reason="python match",
            excluded_reason=None,
            passes_gate=True,
        )
        mock_fetch.return_value = (
            [sk_job],
            ["Profesia"],
            [
                ProviderFetchOutcome(
                    key="profesia",
                    display_name="Profesia",
                    jobs=[sk_job],
                    status="success",
                )
            ],
        )
        mock_gate.return_value = ([(90, sk_job, assessment)], PipelineFilterStats())
        mock_dedupe.return_value = [(90, sk_job, assessment)]

        response = search_jobs(keywords="Python Developer", sources="profesia")
        assert response.diagnostics is not None
        self.assertEqual(len(response.diagnostics.provider_country_diagnostics), 1)
        row = response.diagnostics.provider_country_diagnostics[0]
        self.assertEqual(row.provider, "Profesia")
        self.assertEqual(row.jobs_fetched, 1)
        self.assertEqual(row.slovakia, 1)


class TestCountrySearchDiagnostics(unittest.TestCase):
    def test_country_distribution_buckets(self) -> None:
        jobs = [
            NormalizedJob(
                id="sk",
                title="Python SK",
                company="Acme",
                location="Bratislava, Slovakia",
                salary=None,
                source="Test",
                url="https://example.com/sk",
                description="Python",
                region="slovakia",
            ),
            NormalizedJob(
                id="ww",
                title="Python WW",
                company="Acme",
                location="Remote · Worldwide",
                salary=None,
                source="Test",
                url="https://example.com/ww",
                description="Python remote",
                region="worldwide",
            ),
        ]
        dist = build_country_distribution(jobs)
        self.assertEqual(dist.slovakia, 1)
        self.assertEqual(dist.remote_worldwide, 1)

    @patch("app.services.job_search_service.get_fallback_keywords", return_value=[])
    @patch("app.services.job_search_service._parse_sources", return_value=["remotive"])
    @patch("app.services.job_search_service._fetch_all_sources")
    @patch("app.services.job_search_service._gate_and_score_jobs")
    @patch("app.services.job_search_service._deduplicate")
    def test_search_includes_country_diagnostics(
        self,
        mock_dedupe,
        mock_gate,
        mock_fetch,
        mock_parse_sources,
        mock_fallbacks,
    ) -> None:
        sk_job = NormalizedJob(
            id="sk",
            title="Python Bratislava",
            company="Acme",
            location="Bratislava, Slovakia",
            salary=None,
            source="Remotive",
            url="https://example.com/sk",
            description="Python FastAPI backend",
            tags=["python"],
            region="slovakia",
        )
        assessment = RelevanceAssessment(
            keyword_relevance_score=70,
            role_relevance_score=70,
            tech_relevance_score=70,
            final_relevance_score=70,
            relevance_reason="python match",
            excluded_reason=None,
            passes_gate=True,
        )
        mock_fetch.return_value = ([sk_job], ["Remotive"], [])
        mock_gate.return_value = ([(90, sk_job, assessment)], PipelineFilterStats())
        mock_dedupe.return_value = [(90, sk_job, assessment)]

        response = search_jobs(keywords="Python Developer", sources="remotive")
        assert response.diagnostics is not None
        self.assertEqual(response.diagnostics.total_jobs_found, 1)
        self.assertEqual(response.diagnostics.country_distribution.slovakia, 1)
        self.assertEqual(response.diagnostics.slovakia_jobs_found_before_ranking, 1)
        self.assertEqual(len(response.diagnostics.top_slovakia_before_ranking), 1)
        self.assertEqual(
            response.diagnostics.top_slovakia_before_ranking[0].relevance_score,
            70,
        )

    def test_top_slovakia_uses_relevance_not_total_score(self) -> None:
        low_bonus_job = NormalizedJob(
            id="a",
            title="A",
            company="Co",
            location="Bratislava",
            salary=None,
            source="T",
            url="https://example.com/a",
            description="x",
            region="slovakia",
        )
        high_bonus_job = NormalizedJob(
            id="b",
            title="B",
            company="Co",
            location="Košice",
            salary=None,
            source="T",
            url="https://example.com/b",
            description="x",
            region="slovakia",
        )
        assess_low = RelevanceAssessment(
            keyword_relevance_score=80,
            role_relevance_score=80,
            tech_relevance_score=80,
            final_relevance_score=80,
            relevance_reason="",
            excluded_reason=None,
            passes_gate=True,
        )
        assess_high = RelevanceAssessment(
            keyword_relevance_score=60,
            role_relevance_score=60,
            tech_relevance_score=60,
            final_relevance_score=60,
            relevance_reason="",
            excluded_reason=None,
            passes_gate=True,
        )
        scored = [(50, low_bonus_job, assess_low), (120, high_bonus_job, assess_high)]
        top = top_slovakia_jobs_before_ranking(scored, limit=2)
        self.assertEqual(top[0].url, "https://example.com/a")
        self.assertEqual(top[0].relevance_score, 80)


class TestMaxResultsCap(unittest.TestCase):
    def test_max_results_is_100(self) -> None:
        self.assertEqual(MAX_RESULTS, 100)

    @patch("app.services.job_search_service.get_fallback_keywords", return_value=[])
    @patch("app.services.job_search_service._parse_sources", return_value=["remotive"])
    @patch("app.services.job_search_service._fetch_all_sources")
    @patch("app.services.job_search_service._gate_and_score_jobs")
    @patch("app.services.job_search_service._deduplicate")
    def test_search_caps_at_max_results(
        self,
        mock_dedupe,
        mock_gate,
        mock_fetch,
        mock_parse_sources,
        mock_fallbacks,
    ) -> None:
        jobs = [
            _sample_job("Remotive", f"https://example.com/job/{index}", f"Role {index}")
            for index in range(150)
        ]
        assessments = [
            (
                50,
                job,
                RelevanceAssessment(
                    keyword_relevance_score=50,
                    role_relevance_score=50,
                    tech_relevance_score=50,
                    final_relevance_score=50,
                    relevance_reason="match",
                    excluded_reason=None,
                    passes_gate=True,
                ),
            )
            for job in jobs
        ]
        mock_fetch.return_value = (jobs, ["Remotive"], [])
        mock_gate.return_value = (assessments, PipelineFilterStats(passed_gate=len(assessments)))
        mock_dedupe.return_value = assessments

        response = search_jobs(keywords="Python Developer", sources="remotive")
        self.assertEqual(len(response.results), MAX_RESULTS)
        self.assertEqual(response.diagnostics.results_shown, MAX_RESULTS)


class TestProviderHealthFetch(unittest.TestCase):
    @patch("app.services.job_search_service.ALL_PROVIDERS", {})
    def test_unknown_provider_reports_error(self) -> None:
        outcome = _fetch_provider("missing", keyword="python", location_slug=None)
        self.assertEqual(outcome.status, "error")
        self.assertIsNotNone(outcome.message)


if __name__ == "__main__":
    unittest.main()
