"""Salary period accuracy and display tests."""

from __future__ import annotations

import unittest

from app.schemas.job import JobSearchResult
from app.services.job_providers.nofluffjobs_provider import parse_nofluffjobs_payload
from app.services.salary_normalizer import (
    ParsedSalary,
    apply_salary_sanity_guards,
    build_parsed_salary,
    format_job_salary_display,
    format_salary_display,
    is_suspicious_salary,
    parse_period_from_salary_dict,
    parse_salary,
)
from app.services.telegram_alert_formatter import format_salary


class TestNoFluffJobsSalary(unittest.TestCase):
    def test_yearly_salary_when_period_in_api(self) -> None:
        payload = {
            "postings": [
                {
                    "id": "senior-py",
                    "name": "Acme",
                    "title": "Senior Python Developer",
                    "url": "senior-python-acme",
                    "fullyRemote": True,
                    "requirements": ["Python"],
                    "salary": {
                        "from": 20160,
                        "to": 21840,
                        "currency": "PLN",
                        "type": "b2b",
                        "period": "year",
                    },
                }
            ]
        }
        jobs = parse_nofluffjobs_payload(payload)
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job.salary_period, "year")
        self.assertIn("/year", job.salary or "")
        self.assertNotIn("/month", job.salary or "")

    def test_monthly_salary_when_period_in_api(self) -> None:
        payload = {
            "postings": [
                {
                    "id": "mid-py",
                    "name": "Beta",
                    "title": "Python Developer",
                    "url": "python-beta",
                    "salary": {
                        "from": 18000,
                        "to": 22000,
                        "currency": "PLN",
                        "period": "month",
                    },
                }
            ]
        }
        jobs = parse_nofluffjobs_payload(payload)
        self.assertEqual(jobs[0].salary_period, "month")
        self.assertIn("/month", jobs[0].salary or "")

    def test_unknown_period_without_api_hint(self) -> None:
        payload = {
            "postings": [
                {
                    "id": "ambig",
                    "name": "Gamma",
                    "title": "Developer",
                    "url": "dev-gamma",
                    "salary": {"from": 20160, "to": 21840, "currency": "EUR", "type": "b2b"},
                }
            ]
        }
        jobs = parse_nofluffjobs_payload(payload)
        self.assertEqual(jobs[0].salary_period, "unknown")
        self.assertIn("period unknown", jobs[0].salary or "")


class TestSalarySanityGuards(unittest.TestCase):
    def test_suspicious_monthly_eur(self) -> None:
        parsed = ParsedSalary(
            None,
            20_160,
            21_840,
            "EUR",
            "month",
        )
        self.assertTrue(is_suspicious_salary(parsed))
        guarded = apply_salary_sanity_guards(parsed)
        self.assertEqual(guarded.salary_period, "unknown")
        display = format_salary_display(guarded)
        assert display is not None
        self.assertIn("period unknown", display)

    def test_suspicious_yearly_low(self) -> None:
        parsed = ParsedSalary(None, 8_000, 10_000, "EUR", "year")
        self.assertTrue(is_suspicious_salary(parsed))

    def test_valid_monthly_display(self) -> None:
        parsed = parse_salary("€3000/month")
        self.assertEqual(format_salary_display(parsed), "€3000/month")

    def test_valid_yearly_display(self) -> None:
        parsed = parse_salary("$94k/year")
        display = format_salary_display(parsed)
        assert display is not None
        self.assertIn("/year", display)


class TestTelegramSalaryFormatting(unittest.TestCase):
    def test_telegram_uses_unified_formatter(self) -> None:
        job = JobSearchResult(
            id="1",
            title="Engineer",
            company="Co",
            location="Remote",
            source="Test",
            url="https://example.com",
            description="Python",
            salary_min=94_000,
            salary_max=94_000,
            currency="USD",
            salary_period="year",
        )
        text = format_salary(job)
        self.assertIn("/year", text)
        self.assertIn("94", text)

    def test_telegram_unknown_period(self) -> None:
        job = JobSearchResult(
            id="2",
            title="Engineer",
            company="Co",
            location="Remote",
            source="Test",
            url="https://example.com",
            description="Python",
            salary_min=20_160,
            salary_max=21_840,
            currency="EUR",
            salary_period="unknown",
        )
        text = format_salary(job)
        self.assertIn("period unknown", text)


class TestPeriodParsing(unittest.TestCase):
    def test_parse_period_from_dict(self) -> None:
        self.assertEqual(parse_period_from_salary_dict({"unit": "month"}), "month")
        self.assertEqual(parse_period_from_salary_dict({"salaryPeriod": "year"}), "year")
        self.assertEqual(parse_period_from_salary_dict({"type": "b2b"}), "unknown")


if __name__ == "__main__":
    unittest.main()
