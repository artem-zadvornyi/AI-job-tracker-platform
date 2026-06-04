"""Tests for salary and country priority filtering in job search."""

from __future__ import annotations

import unittest

from app.services.job_providers.base import NormalizedJob
from app.services.job_providers.inference import matches_target_country
from app.services.job_search_service import (
    SalaryFilterConfig,
    _filter_bonus,
    _gate_and_score_jobs,
    _passes_salary_filter,
    _passes_strict_country,
    resolve_search_context,
)
from app.services.country_targeting import passes_slovakia_only


def _job(
    *,
    title: str = "Python Developer",
    url: str = "https://example.com/job",
    location: str = "Remote",
    region: str = "worldwide",
    salary: str | None = None,
    salary_min: float | None = None,
    salary_max: float | None = None,
    currency: str | None = None,
    salary_period: str = "unknown",
    seniority: str = "mid",
) -> NormalizedJob:
    return NormalizedJob(
        id=f"test:{url}",
        title=title,
        company="Acme",
        location=location,
        salary=salary,
        source="Test",
        url=url,
        description=f"{title} Python FastAPI",
        tags=["python"],
        work_mode="remote",
        region=region,
        seniority=seniority,
        salary_raw=salary,
        salary_min=salary_min,
        salary_max=salary_max,
        currency=currency,
        salary_period=salary_period,
    )


class TestUnknownSalaryFilter(unittest.TestCase):
    def test_include_unknown(self) -> None:
        job = _job(salary=None)
        config = SalaryFilterConfig(
            min_salary=2000,
            currency="EUR",
            period="month",
            include_unknown=True,
        )
        self.assertTrue(_passes_salary_filter(job, config))

    def test_exclude_unknown(self) -> None:
        job = _job(salary=None)
        config = SalaryFilterConfig(
            min_salary=2000,
            currency="EUR",
            period="month",
            include_unknown=False,
        )
        self.assertFalse(_passes_salary_filter(job, config))


class TestCountryPriority(unittest.TestCase):
    def test_slovakia_priority_context(self) -> None:
        ctx = resolve_search_context(
            search_mode="slovakia_priority",
            region="everywhere",
            work_mode="any",
        )
        self.assertEqual(ctx.priority_country, "slovakia")
        self.assertIsNone(ctx.strict_country)

    def test_priority_bonus(self) -> None:
        sk_job = _job(location="Bratislava, Slovakia", region="slovakia")
        ww_job = _job(location="Remote · Worldwide", region="worldwide")
        ctx = resolve_search_context(
            search_mode="slovakia_priority",
            region="everywhere",
            work_mode="any",
        )
        config = SalaryFilterConfig(None, "any", "any", True)
        sk_bonus = _filter_bonus(
            sk_job,
            region=ctx.region,
            work_mode=ctx.work_mode,
            seniority="any",
            context=ctx,
            salary_filter=config,
            search_mode="slovakia_priority",
        )
        ww_bonus = _filter_bonus(
            ww_job,
            region=ctx.region,
            work_mode=ctx.work_mode,
            seniority="any",
            context=ctx,
            salary_filter=config,
            search_mode="slovakia_priority",
        )
        self.assertGreater(sk_bonus, ww_bonus)

    def test_matches_germany(self) -> None:
        self.assertTrue(
            matches_target_country(
                "Berlin, Germany",
                "software engineer berlin",
                "germany",
                "germany",
            )
        )


class TestSlovakiaOnlyStrict(unittest.TestCase):
    def test_slovakia_only_blocks_worldwide_remote(self) -> None:
        job = _job(location="Remote · Worldwide", region="worldwide")
        self.assertFalse(passes_slovakia_only(job))


class TestStrictCountryFilter(unittest.TestCase):
    def test_strict_germany_allows_local(self) -> None:
        job = _job(location="Berlin, Germany", region="germany")
        self.assertTrue(_passes_strict_country(job, "germany"))

    def test_strict_germany_blocks_unrelated(self) -> None:
        job = _job(location="New York, USA", region="usa")
        self.assertFalse(_passes_strict_country(job, "germany"))

    def test_strict_germany_allows_remote_germany(self) -> None:
        job = _job(
            location="Remote · Germany",
            region="worldwide",
        )
        self.assertTrue(_passes_strict_country(job, "germany"))

    def test_strict_mode_context(self) -> None:
        ctx = resolve_search_context(
            search_mode="strict_usa",
            region="everywhere",
            work_mode="any",
        )
        self.assertEqual(ctx.strict_country, "usa")


class TestSalaryGateIntegration(unittest.TestCase):
    def test_salary_filter_in_gate(self) -> None:
        low = _job(
            url="https://example.com/low",
            salary="€2000/month",
            salary_min=2000,
            salary_max=2000,
            currency="EUR",
            salary_period="month",
        )
        high = _job(
            url="https://example.com/high",
            salary="€4000/month",
            salary_min=4000,
            salary_max=4000,
            currency="EUR",
            salary_period="month",
        )
        ctx = resolve_search_context(
            search_mode="worldwide_remote",
            region="everywhere",
            work_mode="any",
        )
        salary_filter = SalaryFilterConfig(
            min_salary=3000,
            currency="EUR",
            period="month",
            include_unknown=False,
        )
        scored, _ = _gate_and_score_jobs(
            [low, high],
            keywords=["Python Developer"],
            context=ctx,
            seniority="any",
            salary_filter=salary_filter,
            search_mode="worldwide_remote",
        )
        urls = {job.url for _, job, _ in scored}
        self.assertNotIn("https://example.com/low", urls)
        self.assertIn("https://example.com/high", urls)


class TestJuniorRankingBonus(unittest.TestCase):
    def test_junior_bonus(self) -> None:
        job = _job(seniority="junior", title="Junior Python Developer")
        ctx = resolve_search_context(
            search_mode="worldwide_remote",
            region="everywhere",
            work_mode="any",
        )
        config = SalaryFilterConfig(None, "any", "any", True)
        bonus = _filter_bonus(
            job,
            region=ctx.region,
            work_mode=ctx.work_mode,
            seniority="junior",
            context=ctx,
            salary_filter=config,
            search_mode="worldwide_remote",
        )
        self.assertGreaterEqual(bonus, 5)


if __name__ == "__main__":
    unittest.main()
