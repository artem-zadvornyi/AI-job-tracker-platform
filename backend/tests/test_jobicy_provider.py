"""Tests for Jobicy provider."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from app.services.job_providers import ALL_PROVIDERS, SOURCE_PRESETS
from app.services.job_providers.base import NormalizedJob
from app.services.job_providers.jobicy_provider import (
    JobicyProvider,
    parse_jobicy_payload,
)
from app.services.job_search_service import _deduplicate, _parse_sources
from app.services.job_relevance import RelevanceAssessment

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "jobicy_response.json"


class TestJobicyParser(unittest.TestCase):
    def setUp(self) -> None:
        self.payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    def test_parse_jobicy_payload(self) -> None:
        jobs = parse_jobicy_payload(self.payload)
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0].source, "Jobicy")
        self.assertEqual(jobs[0].title, "Python Backend Engineer")
        self.assertEqual(jobs[0].work_mode, "remote")
        self.assertIn("Engineering", jobs[0].tags)
        self.assertEqual(jobs[0].currency, "USD")
        self.assertEqual(jobs[0].posted_date, "2026-05-20T10:00:00+00:00")

    def test_parse_empty_payload(self) -> None:
        self.assertEqual(parse_jobicy_payload({}), [])
        self.assertEqual(parse_jobicy_payload(None), [])


class TestJobicyProviderFetch(unittest.TestCase):
    def test_fetch_maps_keyword_to_tag_param(self) -> None:
        provider = JobicyProvider()
        with patch(
            "app.services.job_providers.jobicy_provider.urllib.request.urlopen"
        ) as mock_urlopen:
            mock_response = mock_urlopen.return_value.__enter__.return_value
            mock_response.read.return_value = FIXTURE_PATH.read_bytes()
            jobs = provider.fetch_jobs(keyword="Python", limit=10)

        self.assertEqual(len(jobs), 2)
        request = mock_urlopen.call_args[0][0]
        self.assertIn("tag=Python", request.full_url)

    def test_fetch_failure_raises_value_error(self) -> None:
        provider = JobicyProvider()
        with patch(
            "app.services.job_providers.jobicy_provider.urllib.request.urlopen",
            side_effect=TimeoutError("timeout"),
        ):
            with self.assertRaises(ValueError) as ctx:
                provider.fetch_jobs(keyword="Python", limit=5)
        self.assertIn("Jobicy fetch failed", str(ctx.exception))


class TestSourcePresets(unittest.TestCase):
    def test_jobicy_registered(self) -> None:
        self.assertIn("jobicy", ALL_PROVIDERS)
        self.assertEqual(ALL_PROVIDERS["jobicy"].name, "Jobicy")

    def test_remote_preset_includes_jobicy(self) -> None:
        self.assertIn("jobicy", SOURCE_PRESETS["remote"])

    def test_jobicy_only_preset(self) -> None:
        self.assertEqual(SOURCE_PRESETS["jobicy"], ("jobicy",))

    def test_parse_sources_jobicy_preset(self) -> None:
        keys = _parse_sources(None, "jobicy")
        self.assertEqual(keys, ["jobicy"])


class TestJobicyDeduplication(unittest.TestCase):
    def test_dedupe_jobicy_against_same_url(self) -> None:
        job = NormalizedJob(
            id="jobicy:1",
            title="Python Engineer",
            company="Acme",
            location="Remote",
            salary=None,
            source="Jobicy",
            url="https://jobicy.com/jobs/1001-python",
            description="Python role",
            tags=["remote"],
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
        deduped = _deduplicate([(60, job, assessment), (55, job, assessment)])
        self.assertEqual(len(deduped), 1)


if __name__ == "__main__":
    unittest.main()
