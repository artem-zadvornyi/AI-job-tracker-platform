"""Tests for Telegram alert HTML formatting and fit score."""

from __future__ import annotations

import unittest

from app.schemas.job import JobSearchResult
from app.services.telegram_alert_formatter import (
    fit_quality_label,
    fit_score,
    format_digest_html,
    format_instant_summary_html,
    format_job_detail_html,
    format_summary_line,
)


def _job(**overrides) -> JobSearchResult:
    base = dict(
        id="1",
        title="Backend Python Developer",
        company="Example Ltd",
        location="Remote / Europe",
        source="Himalayas",
        url="https://example.com/jobs/1",
        description="Python backend role",
        salary="€3000/month",
        match_score=85,
        matched_skills=["Python", "REST API", "Git"],
        missing_skills=["Django", "Docker"],
    )
    base.update(overrides)
    return JobSearchResult(**base)


class TestFitScore(unittest.TestCase):
    def test_uses_resume_match_score(self) -> None:
        job = _job(match_score=85)
        self.assertEqual(fit_score(job, {"https://x": 50}), 85)

    def test_falls_back_to_relevance(self) -> None:
        job = _job(match_score=None)
        self.assertEqual(
            fit_score(job, {"https://example.com/jobs/1": 72}),
            72,
        )


class TestJobDetailFormatting(unittest.TestCase):
    def test_includes_fit_score_and_skills(self) -> None:
        text = format_job_detail_html(_job(), alert_name="Python roles")
        self.assertIn("<b>Backend Python Developer</b>", text)
        self.assertIn("<b>Fit score:</b> 85%", text)
        self.assertIn("Strong match", text)
        self.assertIn("✅ Python", text)
        self.assertIn("⚠ Docker", text)
        self.assertIn('<a href="https://example.com/jobs/1">Open job</a>', text)

    def test_quality_labels(self) -> None:
        self.assertEqual(fit_quality_label(82), "Strong match")
        self.assertEqual(fit_quality_label(65), "Good match")
        self.assertEqual(fit_quality_label(45), "Possible match")
        self.assertEqual(fit_quality_label(30), "Low match")

    def test_low_score_detail_still_formatted(self) -> None:
        text = format_job_detail_html(
            _job(match_score=52),
            alert_name="Python roles",
        )
        self.assertIn("52%", text)
        self.assertIn("Possible match", text)


class TestSummaryFormatting(unittest.TestCase):
    def test_instant_summary_lists_jobs(self) -> None:
        jobs = [
            _job(title="Role A", company="Co A", match_score=88),
            _job(
                id="2",
                title="Role B",
                company="Co B",
                url="https://example.com/jobs/2",
                match_score=84,
                salary=None,
                salary_min=3000,
                salary_max=3000,
                currency="EUR",
                salary_period="month",
            ),
        ]
        text = format_instant_summary_html(jobs, alert_name="Backend")
        self.assertIn("🚀 <b>2 new jobs found</b>", text)
        self.assertIn("Role A", text)
        self.assertIn("88%", text)
        self.assertIn("84%", text)
        self.assertIn("€3000/month", text)

    def test_digest_header(self) -> None:
        text = format_digest_html([_job()], alert_name="Daily Python")
        self.assertIn("Daily digest · Daily Python", text)
        self.assertIn("1. <b>Backend Python Developer</b>", text)
        self.assertIn('<a href="https://example.com/jobs/1">Open job</a>', text)

    def test_summary_line(self) -> None:
        line = format_summary_line(_job(), 1)
        self.assertIn("85%", line)
        self.assertIn("Strong match", line)
        self.assertIn("Example Ltd", line)
        self.assertIn("Open job</a>", line)


if __name__ == "__main__":
    unittest.main()
