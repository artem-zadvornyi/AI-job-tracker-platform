"""Tests for expanded job provider registry and parsers."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from app.services.job_providers import (
    ALL_PROVIDERS,
    DEFAULT_SOURCE_KEYS,
    SOURCE_PRESETS,
)
from app.services.job_providers.base import NormalizedJob
from app.services.job_providers.himalayas_provider import (
    HimalayasProvider,
    parse_himalayas_payload,
)
from app.services.job_providers.nofluffjobs_provider import parse_nofluffjobs_payload
from app.services.job_providers.startupjobs_provider import parse_startupjobs_payload
from app.services.job_providers.weworkremotely_provider import parse_wwr_feeds
from app.services.job_providers.wellfound_provider import WellfoundProvider
from app.services.job_search_service import _deduplicate, _parse_sources
from app.services.job_relevance import RelevanceAssessment

FIXTURES = Path(__file__).parent / "fixtures"


class TestProviderRegistry(unittest.TestCase):
    def test_all_new_providers_registered(self) -> None:
        expected = {
            "weworkremotely",
            "himalayas",
            "wellfound",
            "eu_startup_jobs",
            "startupjobs",
            "startup_jobs",
            "nofluffjobs",
            "justjoinit",
        }
        self.assertTrue(expected.issubset(set(ALL_PROVIDERS.keys())))

    def test_default_preset_includes_new_sources(self) -> None:
        for key in ("weworkremotely", "himalayas", "nofluffjobs", "justjoinit", "startupjobs"):
            self.assertIn(key, DEFAULT_SOURCE_KEYS)

    def test_remote_preset(self) -> None:
        self.assertIn("weworkremotely", SOURCE_PRESETS["remote"])
        self.assertIn("himalayas", SOURCE_PRESETS["remote"])

    def test_europe_preset(self) -> None:
        self.assertIn("nofluffjobs", SOURCE_PRESETS["europe"])
        self.assertIn("justjoinit", SOURCE_PRESETS["europe"])

    def test_startup_preset(self) -> None:
        self.assertIn("startupjobs", SOURCE_PRESETS["startup"])
        self.assertIn("wellfound", SOURCE_PRESETS["startup"])

    def test_parse_sources_europe_preset(self) -> None:
        keys = _parse_sources(None, "europe")
        self.assertIn("justjoinit", keys)


class TestProviderParsers(unittest.TestCase):
    def test_parse_wwr_feed(self) -> None:
        xml_text = (FIXTURES / "weworkremotely_feed.xml").read_text(encoding="utf-8")
        jobs = parse_wwr_feeds([xml_text])
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].source, "We Work Remotely")
        self.assertIn("Python", jobs[0].title)

    def test_parse_himalayas_payload(self) -> None:
        payload = json.loads((FIXTURES / "himalayas_response.json").read_text())
        jobs = parse_himalayas_payload(payload)
        self.assertEqual(jobs[0].company, "Remote Labs")
        self.assertEqual(jobs[0].currency, "USD")

    def test_parse_nofluffjobs_payload(self) -> None:
        payload = json.loads((FIXTURES / "nofluffjobs_response.json").read_text())
        jobs = parse_nofluffjobs_payload(payload)
        self.assertEqual(jobs[0].region, "poland")
        self.assertIn("Python", jobs[0].tags)

    def test_parse_startupjobs_payload(self) -> None:
        payload = json.loads((FIXTURES / "startupjobs_response.json").read_text())
        jobs = parse_startupjobs_payload(payload)
        self.assertEqual(jobs[0].title, "Python Developer")
        self.assertIn("startupjobs.cz", jobs[0].url)


class TestProviderFailures(unittest.TestCase):
    def test_himalayas_fetch_failure_raises(self) -> None:
        provider = HimalayasProvider()
        with patch(
            "app.services.job_providers.himalayas_provider.fetch_json",
            side_effect=TimeoutError("timeout"),
        ):
            with self.assertRaises(ValueError) as ctx:
                provider.fetch_jobs(keyword="Python", limit=5)
        self.assertIn("Himalayas fetch failed", str(ctx.exception))

    def test_wellfound_blocked_returns_empty(self) -> None:
        provider = WellfoundProvider()
        with patch(
            "app.services.job_providers.wellfound_provider.fetch_text",
            return_value="<html>Just a moment...</html>",
        ):
            jobs = provider.fetch_jobs(keyword="Python", limit=5)
        self.assertEqual(jobs, [])


class TestCrossProviderDedup(unittest.TestCase):
    def test_dedupe_keeps_best_score_across_sources(self) -> None:
        job_a = NormalizedJob(
            id="himalayas:1",
            title="Python Developer",
            company="Acme",
            location="Remote",
            salary=None,
            source="Himalayas",
            url="https://example.com/python-role",
            description="Python backend",
            tags=["python"],
            work_mode="remote",
            region="worldwide",
            seniority="mid",
        )
        job_b = NormalizedJob(
            id="wwr:1",
            title="Python Developer",
            company="Acme",
            location="Remote",
            salary=None,
            source="We Work Remotely",
            url="https://example.com/python-role",
            description="Python backend",
            tags=["python"],
            work_mode="remote",
            region="worldwide",
            seniority="mid",
        )
        assessment = RelevanceAssessment(
            keyword_relevance_score=50,
            role_relevance_score=50,
            tech_relevance_score=50,
            final_relevance_score=50,
            relevance_reason="ok",
            excluded_reason=None,
            passes_gate=True,
        )
        deduped = _deduplicate([(70, job_a, assessment), (60, job_b, assessment)])
        self.assertEqual(len(deduped), 1)
        self.assertEqual(deduped[0][0], 70)


if __name__ == "__main__":
    unittest.main()
