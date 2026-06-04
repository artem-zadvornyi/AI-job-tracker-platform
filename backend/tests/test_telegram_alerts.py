"""Tests for Telegram alerts, verification flow, and scheduler deduplication."""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models.alert import JobAlert, SentJobNotification
from app.models.telegram import TelegramConnection
from app.models.user import User
from app.schemas.alert import JobAlertCreate
from app.schemas.job import JobSearchResult
from app.services import alert_service, telegram_service
from app.services.alert_scheduler import (
    _record_sent,
    _sent_urls,
    process_alert,
)
from app.services.telegram_alert_formatter import MAX_JOBS_INSTANT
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


class TestTelegramVerification(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _make_session()
        user = User(email="dev@example.com", hashed_password="hash", full_name="Dev User")
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        self.user_id = user.id

    def tearDown(self) -> None:
        self.db.close()

    @patch("app.services.telegram_service.settings")
    def test_start_connect_generates_code(self, mock_settings) -> None:
        mock_settings.TELEGRAM_BOT_TOKEN = "token"
        mock_settings.TELEGRAM_BOT_USERNAME = "MyJobBot"

        response = telegram_service.start_telegram_connect(self.db, self.user_id)
        self.assertEqual(len(response.verification_code), 8)
        self.assertIn("/start", response.instructions)

        status = telegram_service.get_telegram_connect_status(self.db, self.user_id)
        self.assertFalse(status.verified)
        self.assertEqual(status.pending_verification_code, response.verification_code)

    def test_verify_code_links_chat(self) -> None:
        connection = TelegramConnection(
            user_id=self.user_id,
            verification_code="ABCD1234",
            is_verified=False,
            notifications_enabled=True,
        )
        self.db.add(connection)
        self.db.commit()

        linked = telegram_service.verify_telegram_code(
            self.db,
            code="ABCD1234",
            chat_id="999001",
            username="jobseeker",
        )
        self.assertIsNotNone(linked)
        assert linked is not None
        self.assertTrue(linked.is_verified)
        self.assertEqual(linked.telegram_chat_id, "999001")
        self.assertIsNone(linked.verification_code)

    @patch("app.services.telegram_service.settings")
    def test_missing_bot_token_blocks_connect_start(self, mock_settings) -> None:
        mock_settings.TELEGRAM_BOT_TOKEN = ""
        mock_settings.TELEGRAM_BOT_USERNAME = ""

        with self.assertRaises(HTTPException):
            telegram_service.start_telegram_connect(self.db, self.user_id)


class TestAlertCreation(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _make_session()
        user = User(email="alerts@example.com", hashed_password="hash", full_name="Alerts User")
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        self.user_id = user.id

    def tearDown(self) -> None:
        self.db.close()

    def test_create_alert_persists_keywords_and_sources(self) -> None:
        created = alert_service.create_alert(
            self.db,
            self.user_id,
            JobAlertCreate(
                name="Python roles",
                keywords=["Python Developer", "Backend Developer"],
                sources=["remotive", "himalayas"],
                frequency_minutes=60,
            ),
        )
        self.assertEqual(created.name, "Python roles")
        self.assertEqual(created.keywords, ["Python Developer", "Backend Developer"])
        self.assertEqual(created.sources, ["remotive", "himalayas"])
        self.assertEqual(created.min_fit_score, 40)

        row = self.db.query(JobAlert).filter(JobAlert.id == created.id).first()
        assert row is not None
        self.assertEqual(json.loads(row.keywords), ["Python Developer", "Backend Developer"])


class TestDuplicatePrevention(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _make_session()
        user = User(email="dedupe@example.com", hashed_password="hash", full_name="Dedupe User")
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        self.user_id = user.id
        self.alert = JobAlert(
            user_id=self.user_id,
            name="Alert",
            keywords=json.dumps(["Python Developer"]),
            search_mode="worldwide_remote",
            seniority="any",
            salary_currency="any",
            salary_period="any",
            include_unknown_salary=True,
            sources=json.dumps(["remotive"]),
            is_active=True,
            frequency_minutes=60,
        )
        self.db.add(self.alert)
        self.db.commit()
        self.db.refresh(self.alert)

    def tearDown(self) -> None:
        self.db.close()

    def test_record_sent_prevents_duplicate_url(self) -> None:
        job = JobSearchResult(
            id="1",
            title="Backend Python Developer",
            company="Example Ltd",
            location="Remote",
            source="Remotive",
            url="https://example.com/jobs/1",
            description="Python backend role",
        )
        first = _record_sent(
            self.db,
            user_id=self.user_id,
            alert_id=self.alert.id,
            job=job,
        )
        second = _record_sent(
            self.db,
            user_id=self.user_id,
            alert_id=self.alert.id,
            job=job,
        )
        self.assertTrue(first)
        self.assertFalse(second)
        self.assertEqual(len(_sent_urls(self.db, self.user_id, self.alert.id)), 1)

    @patch("app.services.alert_scheduler.telegram_notifier.send_alert_batch_sync")
    @patch("app.services.alert_scheduler._search_for_alert")
    def test_scheduler_sends_each_job_once(
        self,
        mock_search,
        mock_send,
    ) -> None:
        connection = TelegramConnection(
            user_id=self.user_id,
            telegram_chat_id="12345",
            is_verified=True,
            notifications_enabled=True,
        )
        self.db.add(connection)
        self.db.commit()

        jobs = [
            JobSearchResult(
                id=str(index),
                title=f"Role {index}",
                company="Co",
                location="Remote",
                source="Remotive",
                url=f"https://example.com/job/{index}",
                description="Python",
                match_score=55,
            )
            for index in range(3)
        ]
        mock_search.return_value = (jobs, {})
        mock_send.return_value = AlertBatchSendResult(
            summary_sent=True,
            jobs_selected=3,
            detail_sent=3,
            detail_failed=0,
            successful_urls=[job.url.strip() for job in jobs],
        )

        result = process_alert(self.db, self.alert, force=True)
        self.assertEqual(result.jobs_sent, 3)
        self.assertEqual(result.jobs_selected, 3)
        mock_send.assert_called_once()

        mock_send.reset_mock()
        mock_send.return_value = AlertBatchSendResult()
        result_again = process_alert(self.db, self.alert, force=True)
        self.assertEqual(result_again.jobs_sent, 0)
        mock_send.assert_not_called()

    @patch("app.services.alert_scheduler.telegram_notifier.send_alert_batch_sync")
    @patch("app.services.alert_scheduler._search_for_alert")
    def test_scheduler_caps_jobs_per_run(
        self,
        mock_search,
        mock_send,
    ) -> None:
        connection = TelegramConnection(
            user_id=self.user_id,
            telegram_chat_id="12345",
            is_verified=True,
            notifications_enabled=True,
        )
        self.db.add(connection)
        self.db.commit()

        mock_search.return_value = (
            [
                JobSearchResult(
                    id=str(index),
                    title=f"Role {index}",
                    company="Co",
                    location="Remote",
                    source="Remotive",
                    url=f"https://example.com/job/{index}",
                    description="Python",
                    match_score=50,
                )
                for index in range(10)
            ],
            {},
        )
        urls = [f"https://example.com/job/{index}" for index in range(MAX_JOBS_INSTANT)]
        mock_send.return_value = AlertBatchSendResult(
            summary_sent=True,
            jobs_selected=MAX_JOBS_INSTANT,
            detail_sent=MAX_JOBS_INSTANT,
            detail_failed=0,
            successful_urls=urls,
        )

        result = process_alert(self.db, self.alert, force=True)
        self.assertEqual(result.jobs_sent, MAX_JOBS_INSTANT)
        sent_jobs = mock_send.call_args.kwargs["jobs"]
        self.assertEqual(len(sent_jobs), MAX_JOBS_INSTANT)


class TestTelegramKeyboard(unittest.TestCase):
    def _job(self) -> JobSearchResult:
        return JobSearchResult(
            id="1",
            title="Backend Python Developer",
            company="Example Ltd",
            location="Remote",
            source="Remotive",
            url="https://example.com/jobs/1",
            description="Python role",
        )

    @patch("app.services.telegram_notifier.settings")
    def test_no_keyboard_for_localhost_app_url(self, mock_settings) -> None:
        from app.services.telegram_notifier import build_job_keyboard

        mock_settings.APP_PUBLIC_URL = "http://localhost:3000"
        self.assertIsNone(build_job_keyboard(self._job()))

    @patch("app.services.telegram_notifier.settings")
    def test_no_keyboard_when_app_url_missing(self, mock_settings) -> None:
        from app.services.telegram_notifier import build_job_keyboard

        mock_settings.APP_PUBLIC_URL = ""
        self.assertIsNone(build_job_keyboard(self._job()))

    @patch("app.services.telegram_notifier.settings")
    def test_keyboard_for_public_https_app_url(self, mock_settings) -> None:
        from app.services.telegram_notifier import build_job_keyboard

        mock_settings.APP_PUBLIC_URL = "https://jobs.example.com"
        keyboard = build_job_keyboard(self._job())
        self.assertIsNotNone(keyboard)
        assert keyboard is not None
        row = keyboard.inline_keyboard[0]
        self.assertEqual(row[0].text, "Open Job")
        self.assertEqual(row[0].url, "https://example.com/jobs/1")
        self.assertEqual(row[1].text, "Open in App")
        self.assertEqual(row[1].url, "https://jobs.example.com/applications")

    def test_message_includes_job_url(self) -> None:
        from app.services.telegram_alert_formatter import format_job_detail_html

        text = format_job_detail_html(self._job(), alert_name="Python alert")
        self.assertIn("https://example.com/jobs/1", text)


class TestMissingBotToken(unittest.TestCase):
    @patch("app.services.telegram_notifier.settings")
    def test_send_without_token_returns_false(self, mock_settings) -> None:
        from app.services.telegram_notifier import send_job_alert_message_sync

        mock_settings.TELEGRAM_BOT_TOKEN = ""
        mock_settings.APP_PUBLIC_URL = ""
        job = JobSearchResult(
            id="1",
            title="Role",
            company="Co",
            location="Remote",
            source="Remotive",
            url="https://example.com/job/1",
            description="Python",
        )
        self.assertFalse(
            send_job_alert_message_sync(chat_id="1", job=job, alert_name="Test")
        )

    def test_start_scheduler_respects_disabled_flag(self) -> None:
        from app.services.alert_scheduler import start_scheduler

        with patch("app.services.alert_scheduler.settings") as mock_settings:
            mock_settings.ALERTS_ENABLED = False
            self.assertIsNone(start_scheduler())


if __name__ == "__main__":
    unittest.main()
