"""We Work Remotely public RSS provider."""

from __future__ import annotations

import urllib.error

from app.services.job_providers.base import JobProvider, NormalizedJob
from app.services.job_providers.http_client import fetch_text, provider_error
from app.services.job_providers.inference import (
    infer_region,
    infer_seniority,
    short_description,
)
from app.services.job_providers.keyword_filter import matches_keyword
from app.services.job_providers.rss_parser import parse_rss_items
from app.services.salary_normalizer import enrich_job_salary

WWR_FEEDS = (
    "https://weworkremotely.com/categories/remote-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-devops-sysadmin-jobs.rss",
)


def parse_wwr_title(title: str) -> tuple[str, str]:
    if ":" in title:
        company, role = title.split(":", 1)
        return company.strip(), role.strip()
    return "Unknown", title.strip()


def parse_wwr_feeds(xml_chunks: list[str]) -> list[NormalizedJob]:
    results: list[NormalizedJob] = []
    seen_links: set[str] = set()
    for xml_text in xml_chunks:
        for item in parse_rss_items(xml_text):
            if item.link in seen_links:
                continue
            seen_links.add(item.link)
            company, role = parse_wwr_title(item.title)
            location = item.region or "Remote"
            tags = [item.category] if item.category else []
            haystack = f"{role} {item.description} {location}"
            job = NormalizedJob(
                id=f"wwr:{item.link.rstrip('/').split('/')[-1]}",
                title=role,
                company=company,
                location=location,
                salary=None,
                source="We Work Remotely",
                url=item.link,
                description=short_description(item.description or role),
                tags=[tag for tag in tags if tag],
                work_mode="remote",
                region=infer_region(location, haystack),
                seniority=infer_seniority(role, haystack),
                posted_date=item.pub_date,
            )
            results.append(enrich_job_salary(job))
    return results


class WeWorkRemotelyProvider(JobProvider):
    name = "We Work Remotely"
    source_key = "weworkremotely"

    def fetch_jobs(
        self,
        *,
        keyword: str | None = None,
        limit: int = 100,
        location_slug: str | None = None,
    ) -> list[NormalizedJob]:
        _ = location_slug
        try:
            xml_chunks = [fetch_text(url) for url in WWR_FEEDS]
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            raise provider_error(self.name, exc) from exc

        jobs = parse_wwr_feeds(xml_chunks)
        if keyword and keyword.strip():
            jobs = [
                job
                for job in jobs
                if matches_keyword(
                    f"{job.title} {job.description} {' '.join(job.tags)}",
                    keyword,
                )
            ]
        return jobs[:limit]
