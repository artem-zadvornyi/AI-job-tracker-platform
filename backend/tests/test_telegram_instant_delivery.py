"""Tests for instant Telegram alert delivery (all scores, send-after-success)."""

from __future__ import annotations

import json
import unittest
from unittest.mock import AsyncMock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models.alert import JobAlert, SentJobNotification
from app.models.telegram import TelegramConnection
from app.models.user import User
from app.schemas.job import JobSearchResult
from app.services.alert_scheduler import _sent_urls, process_alert
from app.services.telegram_alert_formatter import MAX_JOBS_INSTANT
from app.services.telegram_notifier import AlertBatchSendResult, send_alert_batch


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


class TestInstantDetailDelivery(unittest.IsolatedAsyncioTestCase):
    async def test_sends_detail_for_jobs_under_80(self) -> None:
        jobs = [_job(i, 45 + i * 3) for i in range(3)]
        send_calls: list[str] = []

        async def fake_send_job(**kwargs) -> bool:
            send_calls.append(kwargs["job"].url)
            return True

        with patch(
            "app.services.telegram_notifier._send_html_message",
            new_callable=AsyncMock,
            return_value=True,
        ), patch(
            "app.services.telegram_notifier.send_job_alert_message",
            side_effect=fake_send_job,
        ):
            result = await send_alert_batch(
                chat_id="123",
                alert_name="Python",
                jobs=jobs,
                relevance_by_url={},
                delivery_mode="instant",
                action_ids={job.url.strip(): i for i, job in enumerate(jobs)},
            )

        self.assertEqual(result.jobs_selected, 3)
        self.assertEqual(result.detail_sent, 3)
        self.assertEqual(len(send_calls), 3)

    async def test_attempts_five_detail_messages_in_instant_mode(self) -> None:
        jobs = [_job(i, 50) for i in range(7)]
        detail_attempts = 0

        async def fake_send_job(**kwargs) -> bool:
            nonlocal detail_attempts
            detail_attempts += 1
            return True

        with patch(
            "app.services.telegram_notifier._send_html_message",
            new_callable=AsyncMock,
            return_value=True,
        ), patch(
            "app.services.telegram_notifier.send_job_alert_message",
            side_effect=fake_send_job,
        ):
            result = await send_alert_batch(
                chat_id="123",
                alert_name="Test",
                jobs=jobs,
                relevance_by_url={},
                delivery_mode="instant",
            )

        self.assertEqual(result.jobs_selected, MAX_JOBS_INSTANT)
        self.assertEqual(detail_attempts, MAX_JOBS_INSTANT)


class TestSendAfterSuccess(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _make_session()
        user = User(email="tg@example.com", hashed_password="hash", full_name="TG")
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
            min_fit_score=30,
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
    def test_does_not_record_sent_when_telegram_fails(
        self,
        mock_search,
        mock_send,
    ) -> None:
        jobs = [_job(0, 55), _job(1, 58)]
        mock_search.return_value = (jobs, {})
        mock_send.return_value = AlertBatchSendResult(
            summary_sent=True,
            jobs_selected=2,
            detail_sent=0,
            detail_failed=2,
            successful_urls=[],
        )

        result = process_alert(self.db, self.alert, force=True)

        self.assertEqual(result.jobs_sent, 0)
        self.assertEqual(result.jobs_failed, 2)
        self.assertEqual(len(_sent_urls(self.db, self.user_id, self.alert.id)), 0)
        self.assertEqual(
            self.db.query(SentJobNotification).count(),
            0,
        )

    @patch("app.services.alert_scheduler.telegram_notifier.send_alert_batch_sync")
    @patch("app.services.alert_scheduler._search_for_alert")
    def test_records_sent_only_for_successful_urls(
        self,
        mock_search,
        mock_send,
    ) -> None:
        jobs = [_job(0, 52), _job(1, 48), _job(2, 61)]
        mock_search.return_value = (jobs, {})
        mock_send.return_value = AlertBatchSendResult(
            summary_sent=True,
            jobs_selected=3,
            detail_sent=2,
            detail_failed=1,
            successful_urls=[
                "https://example.com/job/0",
                "https://example.com/job/2",
            ],
        )

        result = process_alert(self.db, self.alert, force=True)

        self.assertEqual(result.jobs_found, 3)
        self.assertEqual(result.jobs_after_match_filter, 3)
        self.assertEqual(result.jobs_selected, 3)
        self.assertEqual(result.jobs_sent, 2)
        self.assertEqual(result.jobs_failed, 1)
        self.assertIn("passed match filter 3", result.message)
        self.assertIn("sent 2", result.message)
        self.assertEqual(len(_sent_urls(self.db, self.user_id, self.alert.id)), 2)


if __name__ == "__main__":
    unittest.main()
