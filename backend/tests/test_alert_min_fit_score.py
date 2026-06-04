"""Tests for minimum fit-score filtering on Telegram alerts."""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models.alert import JobAlert, SentJobNotification
from app.models.telegram import TelegramConnection
from app.models.user import User
from app.schemas.alert import JobAlertCreate
from app.schemas.job import JobSearchResult
from app.services import alert_service
from app.services.alert_match_filter import (
    DEFAULT_MIN_FIT_SCORE,
    DEFAULT_MIN_FIT_SCORE_AUTO_SAVE,
    filter_jobs_by_min_fit_score,
)
from app.services.alert_scheduler import process_alert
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


def _job(index: int, match_score: int) -> JobSearchResult:
    return JobSearchResult(
        id=str(index),
        title=f"Role {index}",
        company="Co",
        location="Remote",
        source="Remotive",
        url=f"https://example.com/job/{index}",
        description="Python backend",
        match_score=match_score,
        matched_skills=["Python"],
        missing_skills=["Docker"],
    )


class TestAlertMatchFilter(unittest.TestCase):
    def test_filter_excludes_low_scores(self) -> None:
        jobs = [_job(0, 15), _job(1, 45), _job(2, 70)]
        filtered = filter_jobs_by_min_fit_score(jobs, 40)
        self.assertEqual(len(filtered), 2)
        self.assertEqual({job.match_score for job in filtered}, {45, 70})

    def test_configurable_min_fit_score(self) -> None:
        jobs = [_job(0, 50), _job(1, 60)]
        self.assertEqual(len(filter_jobs_by_min_fit_score(jobs, 55)), 1)
        self.assertEqual(len(filter_jobs_by_min_fit_score(jobs, 30)), 2)


class TestAlertMinFitDefaults(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _make_session()
        user = User(email="minfit@example.com", hashed_password="hash", full_name="User")
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        self.user_id = user.id

    def tearDown(self) -> None:
        self.db.close()

    def test_create_alert_defaults_min_fit_score_to_40(self) -> None:
        created = alert_service.create_alert(
            self.db,
            self.user_id,
            JobAlertCreate(name="Python", keywords=["python"]),
        )
        self.assertEqual(created.min_fit_score, DEFAULT_MIN_FIT_SCORE)
        row = self.db.query(JobAlert).filter(JobAlert.id == created.id).first()
        assert row is not None
        self.assertEqual(row.min_fit_score, 40)

    def test_create_alert_with_auto_save_defaults_min_fit_to_55(self) -> None:
        created = alert_service.create_alert(
            self.db,
            self.user_id,
            JobAlertCreate(
                name="Auto",
                keywords=["python"],
                auto_save_enabled=True,
                auto_save_min_score=80,
            ),
        )
        self.assertEqual(created.min_fit_score, DEFAULT_MIN_FIT_SCORE_AUTO_SAVE)


class TestTelegramMinFitDelivery(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _make_session()
        user = User(email="tg-filter@example.com", hashed_password="hash", full_name="TG")
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        self.user_id = user.id

        self.alert = JobAlert(
            user_id=self.user_id,
            name="Python",
            keywords=json.dumps(["Python"]),
            search_mode="worldwide_remote",
            seniority="any",
            salary_currency="any",
            salary_period="any",
            include_unknown_salary=True,
            sources=json.dumps(["remotive"]),
            is_active=True,
            frequency_minutes=60,
            min_fit_score=40,
        )
        self.db.add(self.alert)
        self.db.commit()
        self.db.refresh(self.alert)

        self.db.add(
            TelegramConnection(
                user_id=self.user_id,
                telegram_chat_id="999",
                is_verified=True,
                notifications_enabled=True,
            )
        )
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()

    @patch("app.services.alert_scheduler.telegram_notifier.send_alert_batch_sync")
    @patch("app.services.alert_scheduler._search_for_alert")
    def test_low_match_jobs_not_sent(
        self,
        mock_search,
        mock_send,
    ) -> None:
        jobs = [_job(0, 15), _job(1, 25), _job(2, 52)]
        mock_search.return_value = (jobs, {})
        mock_send.return_value = AlertBatchSendResult(
            summary_sent=True,
            jobs_selected=1,
            detail_sent=1,
            detail_failed=0,
            successful_urls=["https://example.com/job/2"],
        )

        result = process_alert(self.db, self.alert, force=True)

        mock_send.assert_called_once()
        sent_jobs = mock_send.call_args.kwargs["jobs"]
        self.assertEqual(len(sent_jobs), 1)
        self.assertEqual(sent_jobs[0].match_score, 52)
        self.assertEqual(result.jobs_found, 3)
        self.assertEqual(result.jobs_after_match_filter, 1)
        self.assertEqual(result.jobs_selected, 1)
        self.assertEqual(result.jobs_sent, 1)

    @patch("app.services.alert_scheduler.telegram_notifier.send_alert_batch_sync")
    @patch("app.services.alert_scheduler._search_for_alert")
    def test_no_telegram_when_none_pass_filter(
        self,
        mock_search,
        mock_send,
    ) -> None:
        jobs = [_job(0, 10), _job(1, 20)]
        mock_search.return_value = (jobs, {})

        result = process_alert(self.db, self.alert, force=True)

        mock_send.assert_not_called()
        self.assertEqual(result.jobs_sent, 0)
        self.assertEqual(result.jobs_after_match_filter, 0)
        self.assertIn("0 passed your minimum match score", result.message)

    @patch("app.services.alert_scheduler.telegram_notifier.send_alert_batch_sync")
    @patch("app.services.alert_scheduler._search_for_alert")
    def test_run_now_counts_include_match_filter(
        self,
        mock_search,
        mock_send,
    ) -> None:
        jobs = [_job(0, 15), _job(1, 48), _job(2, 61), _job(3, 72)]
        mock_search.return_value = (jobs, {})
        mock_send.return_value = AlertBatchSendResult(
            summary_sent=True,
            jobs_selected=3,
            detail_sent=3,
            detail_failed=0,
            successful_urls=[
                "https://example.com/job/1",
                "https://example.com/job/2",
                "https://example.com/job/3",
            ],
        )

        result = process_alert(self.db, self.alert, force=True)

        self.assertEqual(result.jobs_found, 4)
        self.assertEqual(result.jobs_after_match_filter, 3)
        self.assertEqual(result.jobs_sent, 3)
        self.assertIn("passed match filter 3", result.message)
        self.assertEqual(
            self.db.query(SentJobNotification).count(),
            3,
        )

    @patch("app.services.alert_scheduler.auto_save_service.maybe_auto_save_from_alert")
    @patch("app.services.alert_scheduler.telegram_notifier.send_alert_batch_sync")
    @patch("app.services.alert_scheduler._search_for_alert")
    def test_auto_save_threshold_independent_of_min_fit(
        self,
        mock_search,
        mock_send,
        mock_auto_save,
    ) -> None:
        self.alert.auto_save_enabled = True
        self.alert.auto_save_min_score = 80
        self.alert.min_fit_score = 40
        self.db.commit()

        jobs = [_job(0, 85)]
        mock_search.return_value = (jobs, {})
        mock_send.return_value = AlertBatchSendResult(
            summary_sent=True,
            jobs_selected=1,
            detail_sent=1,
            detail_failed=0,
            successful_urls=["https://example.com/job/0"],
        )
        mock_auto_save.return_value = object()

        process_alert(self.db, self.alert, force=True)

        mock_auto_save.assert_called_once()
        call_kwargs = mock_auto_save.call_args.kwargs
        self.assertEqual(call_kwargs["job"].match_score, 85)
