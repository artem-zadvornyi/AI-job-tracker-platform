"""Tests for Profesia.sk parser, keywords, diagnostics, and provider."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from app.services.country_targeting import infer_inferred_country
from app.services.job_providers.profesia_diagnostics import (
    ProfesiaFetchDiagnostics,
    detect_parse_failure,
    summarize_profesia_status,
)
from app.services.job_providers.profesia_keywords import expand_profesia_search_terms
from app.services.job_providers.profesia_parser import (
    build_search_url,
    parse_listing_html,
    slugify_keyword,
)
from app.services.job_providers.profesia_provider import ProfesiaProvider
from app.services.provider_diagnostics import ProviderFetchOutcome

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "profesia_listing.html"
LIVE_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "profesia_listing_live.html"


class TestProfesiaParser(unittest.TestCase):
    def setUp(self) -> None:
        self.html = FIXTURE_PATH.read_text(encoding="utf-8")
        self.live_html = LIVE_FIXTURE_PATH.read_text(encoding="utf-8")

    def test_slugify_keyword(self) -> None:
        self.assertEqual(slugify_keyword("Python Developer"), "python-developer")

    def test_build_search_url_uses_search_anywhere(self) -> None:
        url = build_search_url("Python Developer")
        self.assertIn("search_anywhere=", url)
        self.assertIn("informacne-technologie", url)
        self.assertNotIn("python-developer/", url)

    def test_build_search_url_with_location(self) -> None:
        url = build_search_url("Python", location_slug="bratislavsky-kraj")
        self.assertIn("bratislavsky-kraj", url)
        self.assertIn("search_anywhere=", url)
        self.assertIn("Python", url)

    def test_parse_listing_html_fixture(self) -> None:
        jobs = parse_listing_html(self.html)
        self.assertEqual(len(jobs), 3)
        self.assertEqual(jobs[0].title, "Python Developer")
        self.assertEqual(jobs[0].company, "TECHEM spol. s r.o.")
        self.assertEqual(jobs[0].location, "Bratislava")
        self.assertIn("EUR", jobs[0].salary or "")
        self.assertIn("profesia.sk", jobs[0].url)

    def test_parse_live_encoded_html(self) -> None:
        jobs = parse_listing_html(self.live_html)
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0].title, "Backend developer (Python)")
        self.assertEqual(jobs[0].company, "Premedix")
        self.assertEqual(jobs[1].location, "Košice")

    def test_slovak_location_maps_to_slovakia(self) -> None:
        jobs = parse_listing_html(self.live_html)
        for job in jobs:
            country, _ = infer_inferred_country(
                location=job.location,
                haystack=job.title,
                region="slovakia",
            )
            self.assertEqual(country, "slovakia", msg=job.location)

    def test_parse_empty_html(self) -> None:
        self.assertEqual(parse_listing_html(""), [])


class TestProfesiaKeywords(unittest.TestCase):
    def test_python_developer_expansion(self) -> None:
        terms = expand_profesia_search_terms("Python Developer")
        self.assertIn("Python Developer", terms)
        self.assertIn("python", terms)
        self.assertIn("programátor python", terms)
        self.assertIn("junior python", terms)


class TestProfesiaDiagnostics(unittest.TestCase):
    def test_parse_failure_detection(self) -> None:
        html = "<li class='list-row'>...</li>"
        self.assertTrue(detect_parse_failure(html, 0))
        self.assertFalse(detect_parse_failure(html, 2))

    def test_summarize_blocked(self) -> None:
        diag = ProfesiaFetchDiagnostics(keywords_tried=["python"], requests=[])
        status, msg = summarize_profesia_status(
            diagnostics=diag,
            blocked=True,
            parse_failed=False,
            had_http_error=False,
        )
        self.assertEqual(status, "blocked")
        self.assertIn("blocked", msg or "")

    @patch.object(ProfesiaProvider, "_fetch_html_with_status")
    def test_provider_sets_diagnostics_on_success(self, mock_fetch) -> None:
        html = LIVE_FIXTURE_PATH.read_text(encoding="utf-8")
        mock_fetch.return_value = (html, 200)
        provider = ProfesiaProvider()
        jobs = provider.fetch_jobs(keyword="Python Developer", limit=10)
        self.assertGreaterEqual(len(jobs), 2)
        assert provider.last_fetch_diagnostics is not None
        self.assertGreater(provider.last_fetch_diagnostics.total_parsed_unique, 0)
        primary = provider.last_fetch_diagnostics.primary_request()
        assert primary is not None
        self.assertIn("search_anywhere=", primary.request_url)
        self.assertEqual(primary.http_status, 200)
        self.assertGreater(primary.raw_response_bytes, 0)
        self.assertGreater(primary.parsed_jobs_count, 0)
        self.assertTrue(primary.sample_titles)

    @patch.object(ProfesiaProvider, "_fetch_html_with_status")
    def test_provider_blocked_status(self, mock_fetch) -> None:
        mock_fetch.return_value = (
            "<html><body>cf-browser-verification captcha</body></html>",
            403,
        )
        provider = ProfesiaProvider()
        jobs = provider.fetch_jobs(keyword="Python Developer", limit=10)
        self.assertEqual(jobs, [])
        self.assertEqual(provider.last_fetch_status, "blocked")
        assert provider.last_fetch_message
        self.assertIn("blocked", provider.last_fetch_message.lower())

    @patch("app.services.job_search_service._fetch_provider")
    def test_fetch_outcome_includes_profesia_detail(self, mock_fetch) -> None:
        from app.services.job_providers.profesia_diagnostics import (
            ProfesiaRequestDiagnostics,
        )

        detail = ProfesiaFetchDiagnostics(
            keywords_tried=["python"],
            requests=[
                ProfesiaRequestDiagnostics(
                    request_url="https://www.profesia.sk/praca/informacne-technologie/?search_anywhere=python",
                    http_status=200,
                    raw_response_bytes=1000,
                    parsed_jobs_count=5,
                    sample_titles=["Python Dev"],
                    sample_locations=["Bratislava"],
                )
            ],
            total_parsed_unique=5,
            status="success",
        )
        mock_fetch.return_value = ProviderFetchOutcome(
            key="profesia",
            display_name="Profesia",
            jobs=[],
            status="success",
            profesia_detail=detail,
        )
        from app.services.job_search_service import _collect_profesia_diagnostics

        collected = _collect_profesia_diagnostics([mock_fetch.return_value])
        self.assertIs(collected, detail)


if __name__ == "__main__":
    unittest.main()
