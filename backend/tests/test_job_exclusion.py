"""Tests for saved/dismissed/hidden-company job exclusion."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models.alert import JobAlert
from app.models.application import Application
from app.models.job_preference import DismissedJob, HiddenCompany
from app.models.telegram import TelegramConnection
from app.models.user import User
from app.schemas.job import JobSearchResult
from app.schemas.job_preferences import DismissJobRequest, HideCompanyRequest
from app.services import job_exclusion_service, job_preferences_service
from app.services.alert_scheduler import process_alert
from app.services.job_normalization import normalize_company_name, normalize_job_url
from app.services.telegram_notifier import AlertBatchSendResult


def _make_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    return Session()


def _sample_job(
    *,
    url: str = "https://example.com/jobs/1",
    company: str = "Acme Corp",
    title: str = "Engineer",
) -> JobSearchResult:
    return JobSearchResult(
        id=url,
        title=title,
        company=company,
        location="Remote",
        salary=None,
        source="Remotive",
        url=url,
        description="Build things",
        tags=[],
        region="everywhere",
        work_mode="remote",
        seniority="mid",
        posted_date=None,
    )


class TestJobExclusionService(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _make_session()
        user = User(email="dev@example.com", hashed_password="hash", full_name="Dev")
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        self.user_id = user.id

    def tearDown(self) -> None:
        self.db.close()

    def test_saved_job_hidden_from_search(self) -> None:
        url = "https://example.com/jobs/saved-1"
        self.db.add(
            Application(
                user_id=self.user_id,
                company="Acme",
                role="Engineer",
                location="Remote",
                source="Remotive",
                stage="saved",
                job_url=url,
            )
        )
        self.db.commit()

        context = job_exclusion_service.load_exclusion_context(self.db, self.user_id)
        job = _sample_job(url=url)
        self.assertTrue(
            job_exclusion_service.is_job_excluded(job, context, show_saved=False)
        )
        visible = job_exclusion_service.filter_job_results(
            [job], context, show_saved=True
        )
        self.assertEqual(len(visible), 1)

    def test_dismissed_job_hidden_from_search(self) -> None:
        url = "https://example.com/jobs/dismissed-1"
        job_preferences_service.dismiss_job(
            self.db,
            self.user_id,
            DismissJobRequest(url=url, title="Role", company="Acme"),
        )
        context = job_exclusion_service.load_exclusion_context(self.db, self.user_id)
        job = _sample_job(url=url)
        self.assertTrue(
            job_exclusion_service.is_job_excluded(job, context, show_saved=False)
        )

    def test_hidden_company_excluded(self) -> None:
        job_preferences_service.hide_company(
            self.db,
            self.user_id,
            HideCompanyRequest(company="  Acme Corp  "),
        )
        context = job_exclusion_service.load_exclusion_context(self.db, self.user_id)
        job = _sample_job(company="acme corp")
        self.assertTrue(
            job_exclusion_service.is_job_excluded(job, context, show_saved=False)
        )
        self.assertIn(
            normalize_company_name("Acme Corp"),
            context.hidden_companies,
        )

    def test_normalization_matches_trailing_slash(self) -> None:
        self.assertEqual(
            normalize_job_url("https://Example.com/job/"),
            normalize_job_url("https://example.com/job"),
        )


class TestAlertExclusion(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _make_session()
        user = User(email="alerts@example.com", hashed_password="hash", full_name="Alerts")
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        self.user_id = user.id

        self.db.add(
            TelegramConnection(
                user_id=self.user_id,
                telegram_chat_id="12345",
                is_verified=True,
                notifications_enabled=True,
            )
        )
        alert = JobAlert(
            user_id=self.user_id,
            name="Test",
            keywords="python",
            search_mode="everywhere_slovakia_priority",
            seniority="any",
            frequency_minutes=60,
            is_active=True,
            min_fit_score=0,
            salary_currency="any",
            salary_period="any",
        )
        self.db.add(alert)
        self.db.commit()
        self.db.refresh(alert)
        self.alert = alert

    def tearDown(self) -> None:
        self.db.close()

    @patch("app.services.alert_scheduler.telegram_notifier.send_alert_batch_sync")
    @patch("app.services.alert_scheduler._search_for_alert")
    def test_telegram_skips_saved_dismissed_and_hidden(
        self,
        mock_search,
        mock_send,
    ) -> None:
        saved_url = "https://example.com/saved"
        dismissed_url = "https://example.com/dismissed"
        hidden_co_url = "https://example.com/hidden-co"
        fresh_url = "https://example.com/fresh"

        self.db.add(
            Application(
                user_id=self.user_id,
                company="Saved Co",
                role="Dev",
                location="Remote",
                source="Remotive",
                stage="saved",
                job_url=saved_url,
            )
        )
        self.db.add(
            DismissedJob(
                user_id=self.user_id,
                job_url=dismissed_url,
                job_url_normalized=normalize_job_url(dismissed_url),
            )
        )
        self.db.add(
            HiddenCompany(
                user_id=self.user_id,
                company="Blocked Inc",
                company_normalized=normalize_company_name("Blocked Inc"),
            )
        )
        self.db.commit()

        mock_search.return_value = (
            [
                _sample_job(url=saved_url, company="Saved Co"),
                _sample_job(url=dismissed_url, company="Other"),
                _sample_job(url=hidden_co_url, company="Blocked Inc"),
                _sample_job(url=fresh_url, company="Fresh Co", title="Fresh"),
            ],
            {},
        )
        mock_send.return_value = AlertBatchSendResult(
            summary_sent=True,
            jobs_selected=1,
            detail_sent=1,
            detail_failed=0,
            successful_urls=[fresh_url],
        )

        result = process_alert(self.db, self.alert, force=True)

        self.assertEqual(result.jobs_sent, 1)
        sent_jobs = mock_send.call_args.kwargs["jobs"]
        self.assertEqual(len(sent_jobs), 1)
        self.assertEqual(sent_jobs[0].url.strip(), fresh_url)
