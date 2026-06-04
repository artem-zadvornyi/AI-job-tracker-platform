"""Tests for salary parsing and normalization."""

from __future__ import annotations

import unittest

from app.services.salary_normalizer import (
    enrich_job_salary,
    format_salary_display,
    parse_salary,
    salary_meets_minimum,
)
from app.services.job_providers.base import NormalizedJob


class TestSalaryParser(unittest.TestCase):
    def test_range_usd_k(self) -> None:
        parsed = parse_salary("$80k - $120k")
        self.assertEqual(parsed.salary_min, 80000)
        self.assertEqual(parsed.salary_max, 120000)
        self.assertEqual(parsed.currency, "USD")
        self.assertEqual(parsed.salary_period, "year")

    def test_eur_monthly(self) -> None:
        parsed = parse_salary("€3000/month")
        self.assertEqual(parsed.salary_min, 3000)
        self.assertEqual(parsed.currency, "EUR")
        self.assertEqual(parsed.salary_period, "month")

    def test_hourly_eur(self) -> None:
        parsed = parse_salary("20 EUR/hour")
        self.assertEqual(parsed.salary_min, 20)
        self.assertEqual(parsed.currency, "EUR")
        self.assertEqual(parsed.salary_period, "hour")

    def test_hourly_range(self) -> None:
        parsed = parse_salary("$90 - $150 /hour")
        self.assertEqual(parsed.salary_min, 90)
        self.assertEqual(parsed.salary_max, 150)
        self.assertEqual(parsed.salary_period, "hour")

    def test_from_amount(self) -> None:
        parsed = parse_salary("From 2500 EUR")
        self.assertEqual(parsed.salary_min, 2500)
        self.assertEqual(parsed.currency, "EUR")

    def test_up_to_amount(self) -> None:
        parsed = parse_salary("Up to 100000 USD")
        self.assertEqual(parsed.salary_max, 100000)
        self.assertEqual(parsed.currency, "USD")

    def test_missing_salary(self) -> None:
        parsed = parse_salary(None)
        self.assertIsNone(parsed.salary_min)
        self.assertIsNone(parsed.salary_max)
        self.assertEqual(parsed.salary_period, "unknown")

    def test_weird_string_does_not_crash(self) -> None:
        parsed = parse_salary("TBD negotiable based on experience!!!")
        self.assertEqual(parsed.salary_period, "unknown")

    def test_format_display(self) -> None:
        parsed = parse_salary("€2500/month")
        self.assertEqual(format_salary_display(parsed), "€2500/month")

    def test_enrich_job_salary(self) -> None:
        job = NormalizedJob(
            id="test:1",
            title="Dev",
            company="Acme",
            location="Remote",
            salary="$80k - $120k",
            source="Test",
            url="https://example.com",
            description="Python",
        )
        enriched = enrich_job_salary(job)
        self.assertEqual(enriched.salary_min, 80000)
        self.assertEqual(enriched.currency, "USD")
        self.assertIsNotNone(enriched.salary)


class TestSalaryFiltering(unittest.TestCase):
    def test_meets_minimum_monthly(self) -> None:
        parsed = parse_salary("€3000/month")
        self.assertTrue(
            salary_meets_minimum(
                parsed,
                min_salary=2500,
                filter_currency="EUR",
                filter_period="month",
            )
        )

    def test_below_minimum(self) -> None:
        parsed = parse_salary("€2000/month")
        self.assertFalse(
            salary_meets_minimum(
                parsed,
                min_salary=2500,
                filter_currency="EUR",
                filter_period="month",
            )
        )

    def test_currency_mismatch(self) -> None:
        parsed = parse_salary("$5000/month")
        self.assertFalse(
            salary_meets_minimum(
                parsed,
                min_salary=2000,
                filter_currency="EUR",
                filter_period="month",
            )
        )


if __name__ == "__main__":
    unittest.main()
