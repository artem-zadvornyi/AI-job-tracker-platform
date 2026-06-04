"""Ready-to-apply pipeline: readiness, status transitions, Telegram save."""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models.application import Application
from app.models.telegram import TelegramConnection  # noqa: F401
from app.models.telegram_alert_action import TelegramAlertAction  # noqa: F401
from app.models.user import User
from app.repositories import application_repository as app_repo
from app.schemas.application import ApplicationCreate
from app.schemas.job import JobSaveRequest
from app.services import application_service
from app.services.application_readiness_service import evaluate_application_readiness
from app.services.application_status_service import (
    ensure_application_pipeline_status,
    infer_application_status_from_stage,
    resolve_application_status,
)
from app.services.job_save_service import save_job_as_application
from app.services.telegram_alert_action_service import handle_save_action


def _session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine)()


class TestReadinessEngine(unittest.TestCase):
    def _app(self, **kwargs) -> Application:
        row = Application(
            user_id=1,
            company="Co",
            role="Backend Python Developer",
            location="Remote",
            **kwargs,
        )
        return row

    def test_needs_resume_when_many_missing(self) -> None:
        result = evaluate_application_readiness(
            self._app(missing_skills=json.dumps(["A", "B", "C", "D", "E"]))
        )
        self.assertEqual(result.status, "needs_resume_update")
        self.assertIn("Missing 5", result.reason)

    def test_needs_cover_letter(self) -> None:
        result = evaluate_application_readiness(
            self._app(missing_skills=json.dumps(["Docker"]), matched_skills=json.dumps(["Python"]))
        )
        self.assertEqual(result.status, "needs_cover_letter")
        self.assertEqual(result.reason, "No cover letter generated")

    def test_ready_to_apply(self) -> None:
        result = evaluate_application_readiness(
            self._app(
                missing_skills=json.dumps(["Docker"]),
                matched_skills=json.dumps(["Python", "Git"]),
                cover_letter_short="Hello",
            )
        )
        self.assertEqual(result.status, "ready_to_apply")
        self.assertEqual(result.reason, "Ready to apply")


class TestApplicationPipelineService(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _session()
        user = User(email="pipe@example.com", hashed_password="hash", full_name="Pipe")
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        self.user_id = user.id

    def tearDown(self) -> None:
        self.db.close()

    def test_create_evaluates_readiness(self) -> None:
        created = application_service.create_application(
            self.db,
            self.user_id,
            ApplicationCreate(
                company="Acme",
                role="Python Dev",
                location="Remote",
                missing_skills=["A", "B", "C", "D", "E"],
                match_explanation="preset",
                priority_score=50,
            ),
        )
        self.assertEqual(created.application_status, "needs_resume_update")

    def test_mark_applied_transition(self) -> None:
        created = application_service.create_application(
            self.db,
            self.user_id,
            ApplicationCreate(
                company="Acme",
                role="Python Dev",
                location="Remote",
                missing_skills=["Git"],
                cover_letter_short="Hi",
            ),
        )
        result = application_service.mark_applied(
            self.db, self.user_id, int(created.id)
        )
        self.assertEqual(result.application_status, "applied")
        row = app_repo.get_user_application(self.db, self.user_id, int(created.id))
        assert row is not None
        self.assertEqual(row.application_status, "applied")
        self.assertEqual(row.stage, "applied")

    def test_evaluate_after_cover_letter(self) -> None:
        created = application_service.create_application(
            self.db,
            self.user_id,
            ApplicationCreate(
                company="Acme",
                role="Python Dev",
                location="Remote",
                missing_skills=["Git"],
            ),
        )
        application_service.generate_cover_letter(
            self.db, self.user_id, int(created.id)
        )
        evaluated = application_service.evaluate_application(
            self.db, self.user_id, int(created.id)
        )
        self.assertEqual(evaluated.application_status, "ready_to_apply")

    def test_list_grouping_by_status(self) -> None:
        application_service.create_application(
            self.db,
            self.user_id,
            ApplicationCreate(
                company="A",
                role="R1",
                location="Remote",
                missing_skills=["a", "b", "c", "d"],
            ),
        )
        ready = application_service.create_application(
            self.db,
            self.user_id,
            ApplicationCreate(
                company="B",
                role="R2",
                location="Remote",
                missing_skills=["x"],
                cover_letter_short="letter",
            ),
        )
        application_service.mark_applied(self.db, self.user_id, int(ready.id))

        apps = application_service.list_applications(self.db, self.user_id)
        statuses = {app.application_status for app in apps}
        self.assertIn("needs_resume_update", statuses)
        self.assertIn("applied", statuses)


class TestTelegramSaveReadiness(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _session()
        user = User(email="tg-pipe@example.com", hashed_password="hash", full_name="TG")
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        self.user_id = user.id

        from app.schemas.job import JobSearchResult

        self.db.add(
            TelegramConnection(
                user_id=self.user_id,
                telegram_chat_id="123",
                is_verified=True,
                notifications_enabled=True,
            )
        )
        job = JobSearchResult(
            id="1",
            title="Python Dev",
            company="Co",
            location="Remote",
            source="Remotive",
            url="https://example.com/j/1",
            description="Python FastAPI Docker PostgreSQL SQL Git",
            match_score=55,
            matched_skills=["Python"],
            missing_skills=["FastAPI", "Docker", "PostgreSQL", "SQL", "Git"],
        )
        self.action = TelegramAlertAction(
            user_id=self.user_id,
            alert_id=1,
            job_payload=json.dumps(job.model_dump(mode="json")),
            job_url=job.url,
            status="pending",
        )
        self.db.add(self.action)
        self.db.commit()
        self.db.refresh(self.action)

    def tearDown(self) -> None:
        self.db.close()

    def test_telegram_save_includes_status(self) -> None:
        message = handle_save_action(
            self.db,
            action_id=self.action.id,
            chat_id="123",
        )
        self.assertIn("Saved.", message)
        self.assertIn("Status:", message)
        self.assertIn("Needs", message)


class TestLegacyApplicationListing(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _session()
        user = User(email="legacy@example.com", hashed_password="hash", full_name="Legacy")
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        self.user_id = user.id

    def tearDown(self) -> None:
        self.db.close()

    def test_infer_status_from_legacy_stage(self) -> None:
        self.assertEqual(infer_application_status_from_stage("applied"), "applied")
        self.assertEqual(infer_application_status_from_stage("saved"), "saved")

    def test_invalid_application_status_backfilled_from_stage(self) -> None:
        row = Application(
            user_id=self.user_id,
            company="Legacy Co",
            role="Backend Dev",
            location="Remote",
            stage="applied",
            application_status="legacy_unknown",
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)

        ensure_application_pipeline_status(self.db, row, evaluate_readiness=False)
        self.db.commit()
        self.db.refresh(row)

        self.assertEqual(row.application_status, "applied")
        self.assertTrue(row.status_reason)

    def test_legacy_saved_application_appears_in_list_api(self) -> None:
        row = Application(
            user_id=self.user_id,
            company="Old Saved",
            role="Python Engineer",
            location="Remote",
            stage="saved",
            application_status="saved",
            missing_skills=json.dumps(["Docker", "SQL"]),
        )
        self.db.add(row)
        self.db.commit()

        listed = application_service.list_applications(self.db, self.user_id)
        companies = {app.company for app in listed}
        self.assertIn("Old Saved", companies)
        match = next(app for app in listed if app.company == "Old Saved")
        self.assertIn(
            match.application_status,
            {"saved", "needs_resume_update", "needs_cover_letter", "ready_to_apply"},
        )
        self.assertTrue(match.status_reason)

    def test_telegram_saved_application_in_listing(self) -> None:
        from app.schemas.job import JobSearchResult

        body = JobSaveRequest(
            title="Telegram Role",
            company="TG Co",
            location="Remote",
            url="https://example.com/tg-job",
            description="Python backend",
            match_score=60,
            matched_skills=["Python"],
            missing_skills=["Docker"],
        )
        save_job_as_application(self.db, self.user_id, body)

        listed = application_service.list_applications(self.db, self.user_id)
        self.assertTrue(any(app.company == "TG Co" for app in listed))


class TestResolveApplicationStatus(unittest.TestCase):
    def test_resolve_prefers_valid_application_status(self) -> None:
        row = Application(
            user_id=1,
            company="Co",
            role="Role",
            location="Remote",
            stage="saved",
            application_status="ready_to_apply",
        )
        self.assertEqual(resolve_application_status(row), "ready_to_apply")


if __name__ == "__main__":
    unittest.main()
