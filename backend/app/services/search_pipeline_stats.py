"""Structured counts for the job search filter pipeline."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class PipelineFilterStats:
    raw_jobs_fetched: int = 0
    removed_irrelevant_role: int = 0
    removed_country_search_mode: int = 0
    removed_salary: int = 0
    removed_relevance: int = 0
    passed_gate: int = 0
    removed_as_duplicates: int = 0
    results_shown: int = 0

    def merge(self, other: PipelineFilterStats) -> PipelineFilterStats:
        return PipelineFilterStats(
            raw_jobs_fetched=self.raw_jobs_fetched + other.raw_jobs_fetched,
            removed_irrelevant_role=self.removed_irrelevant_role
            + other.removed_irrelevant_role,
            removed_country_search_mode=self.removed_country_search_mode
            + other.removed_country_search_mode,
            removed_salary=self.removed_salary + other.removed_salary,
            removed_relevance=self.removed_relevance + other.removed_relevance,
            passed_gate=self.passed_gate + other.passed_gate,
            removed_as_duplicates=self.removed_as_duplicates
            + other.removed_as_duplicates,
            results_shown=other.results_shown or self.results_shown,
        )
