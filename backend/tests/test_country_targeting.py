"""Country inference, Slovakia-only filter, and priority ranking."""

from __future__ import annotations

import unittest

from app.services.country_targeting import (
    infer_country_profile,
    infer_inferred_country,
    passes_slovakia_only,
)
from app.services.job_providers.base import NormalizedJob
from app.services.job_search_service import (
    SalaryFilterConfig,
    _gate_and_score_jobs,
    _passes_salary_filter,
    resolve_search_context,
)


def _job(
    *,
    title: str = "Python Developer",
    url: str = "https://example.com/job",
    location: str = "Remote",
    region: str = "worldwide",
    description: str = "Python FastAPI backend",
    salary_min: float | None = None,
    salary_max: float | None = None,
    currency: str | None = None,
    salary_period: str = "unknown",
) -> NormalizedJob:
    return NormalizedJob(
        id=f"test:{url}",
        title=title,
        company="Acme",
        location=location,
        salary=None,
        source="Test",
        url=url,
        description=description,
        tags=["python"],
        work_mode="remote",
        region=region,
        seniority="mid",
        salary_min=salary_min,
        salary_max=salary_max,
        currency=currency,
        salary_period=salary_period,
    )


class TestCountryInference(unittest.TestCase):
    def test_bratislava_slovakia(self) -> None:
        country, _ = infer_inferred_country(
            location="Bratislava, Slovakia",
            haystack="python developer",
            region="unknown",
        )
        self.assertEqual(country, "slovakia")

    def test_kosice_variants(self) -> None:
        for loc in ("Košice, Slovakia", "Kosice, SK"):
            country, _ = infer_inferred_country(
                location=loc,
                haystack="",
                region="unknown",
            )
            self.assertEqual(country, "slovakia", msg=loc)

    def test_slovensko(self) -> None:
        country, _ = infer_inferred_country(
            location="Remote",
            haystack="role based in Slovensko",
            region="unknown",
        )
        self.assertEqual(country, "slovakia")

    def test_prague_czechia(self) -> None:
        for loc in ("Prague, Czechia", "Praha"):
            country, _ = infer_inferred_country(
                location=loc,
                haystack="",
                region="unknown",
            )
            self.assertEqual(country, "czechia", msg=loc)

    def test_krakow_poland(self) -> None:
        for loc in ("Kraków", "Krakow, Poland"):
            country, _ = infer_inferred_country(
                location=loc,
                haystack="",
                region="unknown",
            )
            self.assertEqual(country, "poland", msg=loc)

    def test_vienna_austria(self) -> None:
        for loc in ("Vienna, Austria", "Wien"):
            country, _ = infer_inferred_country(
                location=loc,
                haystack="",
                region="unknown",
            )
            self.assertEqual(country, "austria", msg=loc)

    def test_germany_deutschland(self) -> None:
        for loc in ("Berlin, Germany", "Deutschland · Munich"):
            country, _ = infer_inferred_country(
                location=loc,
                haystack="",
                region="unknown",
            )
            self.assertEqual(country, "germany", msg=loc)


class TestSlovakiaOnlyFilter(unittest.TestCase):
    def test_blocks_generic_worldwide_remote(self) -> None:
        job = _job(location="Remote · Worldwide", region="worldwide")
        self.assertFalse(passes_slovakia_only(job))

    def test_allows_remote_slovakia(self) -> None:
        job = _job(
            location="Remote · Slovakia",
            region="worldwide",
            description="Remote work from Slovakia",
        )
        self.assertTrue(passes_slovakia_only(job))

    def test_allows_bratislava_onsite(self) -> None:
        job = NormalizedJob(
            id="test:onsite",
            title="Developer",
            company="Acme",
            location="Bratislava",
            salary=None,
            source="Test",
            url="https://example.com/onsite",
            description="Python",
            work_mode="onsite",
            region="slovakia",
        )
        self.assertTrue(passes_slovakia_only(job))


class TestSlovakiaPriorityRanking(unittest.TestCase):
    def test_slovakia_ranks_above_worldwide(self) -> None:
        sk = _job(
            url="https://example.com/sk",
            location="Bratislava, Slovakia",
            region="slovakia",
        )
        ww = _job(
            url="https://example.com/ww",
            location="Remote · Worldwide",
            region="worldwide",
        )
        ctx = resolve_search_context(
            search_mode="slovakia_priority",
            region="everywhere",
            work_mode="any",
        )
        config = SalaryFilterConfig(None, "any", "any", True)
        scored, _ = _gate_and_score_jobs(
            [sk, ww],
            keywords=["Python Developer"],
            context=ctx,
            seniority="any",
            salary_filter=config,
            search_mode="slovakia_priority",
        )
        by_url = {job.url: score for score, job, _ in scored}
        self.assertGreater(
            by_url.get("https://example.com/sk", 0),
            by_url.get("https://example.com/ww", 0),
        )


class TestSalaryUnknownRanking(unittest.TestCase):
    def test_unknown_kept_but_ranked_lower(self) -> None:
        known = _job(
            url="https://example.com/known",
            salary_min=35000,
            salary_max=40000,
            currency="EUR",
            salary_period="year",
        )
        unknown = _job(url="https://example.com/unknown")
        ctx = resolve_search_context(
            search_mode="slovakia_priority",
            region="everywhere",
            work_mode="any",
        )
        salary_filter = SalaryFilterConfig(
            min_salary=28000,
            currency="EUR",
            period="year",
            include_unknown=True,
        )
        self.assertTrue(_passes_salary_filter(unknown, salary_filter))
        scored, _ = _gate_and_score_jobs(
            [known, unknown],
            keywords=["Python Developer"],
            context=ctx,
            seniority="any",
            salary_filter=salary_filter,
            search_mode="slovakia_priority",
        )
        by_url = {job.url: score for score, job, _ in scored}
        self.assertIn("https://example.com/unknown", by_url)
        self.assertIn("https://example.com/known", by_url)
        self.assertGreater(
            by_url["https://example.com/known"],
            by_url["https://example.com/unknown"],
        )


class TestCountryProfileFields(unittest.TestCase):
    def test_profile_has_rank_and_remote(self) -> None:
        profile = infer_country_profile(
            location="Bratislava",
            haystack="python",
            region="slovakia",
            work_mode="remote",
        )
        self.assertEqual(profile.inferred_country, "slovakia")
        self.assertEqual(profile.country_rank, 1)
        self.assertTrue(profile.is_remote_compatible)


if __name__ == "__main__":
    unittest.main()
