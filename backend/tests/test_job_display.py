"""Tests for job display sanitization."""

from __future__ import annotations

import unittest

from app.services.job_display import (
    format_posted_date,
    is_plausible_salary_amount,
    sanitize_salary_fields,
)


class TestPostedDateFormatting(unittest.TestCase):
    def test_unix_seconds_to_iso_date(self) -> None:
        self.assertEqual(format_posted_date("1776837184"), "2026-04-22")

    def test_unix_milliseconds_to_iso_date(self) -> None:
        self.assertEqual(format_posted_date(1776837184000), "2026-04-22")

    def test_iso_string_preserved(self) -> None:
        self.assertEqual(format_posted_date("2026-01-15T10:00:00Z"), "2026-01-15")

    def test_garbage_returns_none(self) -> None:
        self.assertIsNone(format_posted_date("not-a-date"))


class TestSalarySanitization(unittest.TestCase):
    def test_rejects_timestamp_as_salary(self) -> None:
        self.assertFalse(is_plausible_salary_amount(1776837184, "year"))

    def test_accepts_normal_year_salary(self) -> None:
        self.assertTrue(is_plausible_salary_amount(85000, "year"))

    def test_sanitize_strips_timestamp_fields(self) -> None:
        salary, _, salary_min, salary_max, currency, period = sanitize_salary_fields(
            salary="1776837184",
            salary_raw=None,
            salary_min=1776837184,
            salary_max=None,
            currency="USD",
            salary_period="year",
        )
        self.assertIsNone(salary_min)
        self.assertIsNone(salary_max)
        self.assertIsNone(salary)
        self.assertEqual(period, "unknown")


if __name__ == "__main__":
    unittest.main()
