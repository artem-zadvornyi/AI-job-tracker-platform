"""Tests for Smart Application Assistant features."""

from __future__ import annotations

import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models.alert import JobAlert
from app.models.resume import Resume
from app.models.user import User
from app.repositories import application_repository as app_repo
from app.schemas.application import ApplicationCreate
from app.schemas.job import JobSaveRequest, JobSearchResult
from app.services import application_service, auto_save_service
from app.services.application_tailoring_service import build_tailoring_insights
from app.services.cover_letter_service import generate_cover_letter
from app.services.job_save_service import save_job_as_application
from app.services.priority_score_service import compute_priority_score


def _make_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    return Session()


def _seed_user(db) -> int:
    user = User(email="smart@example.com", hashed_password="hash", full_name="Smart User")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user.id


class TestPriorityScore(unittest.TestCase):
    def test_remote_slovakia_boosts_priority(self) -> None:
        remote_sk = compute_priority_score(
            match_score=85,
            location="Remote · Slovakia",
            salary="€60,000",
            search_mode="everywhere_slovakia_priority",
        )
        onsite_us = compute_priority_score(
            match_score=85,
            location="New York, USA",
            salary="€60,000",
            search_mode="everywhere_slovakia_priority",
        )
        self.assertGreater(remote_sk, onsite_us)

    def test_higher_match_increases_priority(self) -> None:
        low = compute_priority_score(match_score=70, location="Remote")
        high = compute_priority_score(match_score=90, location="Remote")
        self.assertGreater(high, low)


class TestAutoSave(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _make_session()
        self.user_id = _seed_user(self.db)
        self.alert = JobAlert(
            user_id=self.user_id,
            name="Python roles",
            keywords='["python"]',
            auto_save_enabled=True,
            auto_save_min_score=80,
        )
        self.db.add(self.alert)
        self.db.commit()
        self.db.refresh(self.alert)

    def tearDown(self) -> None:
        self.db.close()

    def test_auto_save_when_score_meets_threshold(self) -> None:
        job = JobSearchResult(
            id="job-1",
            title="Senior Python Engineer",
            company="Acme",
            location="Remote · Slovakia",
            source="Remotive",
            url="https://example.com/jobs/1",
            description="Python FastAPI backend role",
            match_score=88,
        )

        saved = auto_save_service.maybe_auto_save_from_alert(
            self.db,
            user_id=self.user_id,
            alert=self.alert,
            job=job,
        )

        self.assertIsNotNone(saved)
        self.assertTrue(saved.auto_saved)
        self.assertEqual(saved.match_score, 88)
        self.assertIsNotNone(saved.priority_score)

    def test_auto_save_skips_below_threshold(self) -> None:
        job = JobSearchResult(
            id="job-2",
            title="Junior Python",
            company="Beta",
            location="Remote",
            source="Remotive",
            url="https://example.com/jobs/2",
            description="Python scripting",
            match_score=72,
        )

        saved = auto_save_service.maybe_auto_save_from_alert(
            self.db,
            user_id=self.user_id,
            alert=self.alert,
            job=job,
        )
        self.assertIsNone(saved)

    def test_auto_save_skips_duplicate(self) -> None:
        job = JobSearchResult(
            id="job-3",
            title="Python Dev",
            company="Gamma",
            location="Remote",
            source="Remotive",
            url="https://example.com/jobs/3",
            description="Python",
            match_score=90,
        )

        first = auto_save_service.maybe_auto_save_from_alert(
            self.db,
            user_id=self.user_id,
            alert=self.alert,
            job=job,
        )
        second = auto_save_service.maybe_auto_save_from_alert(
            self.db,
            user_id=self.user_id,
            alert=self.alert,
            job=job,
        )

        self.assertIsNotNone(first)
        self.assertIsNone(second)


class TestCoverLetterGeneration(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _make_session()
        self.user_id = _seed_user(self.db)
        resume = Resume(
            user_id=self.user_id,
            filename="resume.txt",
            extracted_text="Senior Python engineer with FastAPI and PostgreSQL experience.",
            extracted_skills='["Python", "FastAPI", "PostgreSQL"]',
        )
        self.db.add(resume)
        self.db.commit()

        row = app_repo.create_application(
            self.db,
            self.user_id,
            ApplicationCreate(
                company="Acme",
                role="Backend Engineer",
                location="Remote",
                notes="URL: https://example.com/job\n\nBuild APIs with Python.",
                match_score=85,
                matched_skills=["Python", "FastAPI"],
                missing_skills=["Kubernetes"],
                strengths=["Python experience aligns with the role"],
                match_explanation="Strong fit for backend work.",
                priority_score=80,
            ),
        )
        self.application_id = row.id

    def tearDown(self) -> None:
        self.db.close()

    def test_generate_cover_letter_endpoint_logic(self) -> None:
        result = application_service.generate_cover_letter(
            self.db,
            self.user_id,
            self.application_id,
        )

        self.assertIn("Acme", result.cover_letter_short)
        self.assertIn("Backend Engineer", result.cover_letter_full)
        self.assertGreater(len(result.cover_letter_full), len(result.cover_letter_short))

        row = app_repo.get_user_application(
            self.db, self.user_id, self.application_id
        )
        assert row is not None
        self.assertEqual(row.cover_letter_short, result.cover_letter_short)
        self.assertEqual(row.cover_letter_full, result.cover_letter_full)

    def test_cover_letter_service_uses_resume_and_job(self) -> None:
        draft = generate_cover_letter(
            company="Acme",
            role="Backend Engineer",
            description="Python FastAPI microservices",
            resume_text="Senior Python engineer with FastAPI",
            matched_skills=["Python", "FastAPI"],
            missing_skills=["Kubernetes"],
            strengths=["Backend/API focus matches your profile"],
        )
        self.assertIn("Python", draft.full)
        self.assertIn("Acme", draft.short)


class TestTailoringOnSave(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _make_session()
        self.user_id = _seed_user(self.db)
        resume = Resume(
            user_id=self.user_id,
            filename="resume.txt",
            extracted_text="Python developer with Django and PostgreSQL.",
            extracted_skills='["Python", "Django", "PostgreSQL"]',
        )
        self.db.add(resume)
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()

    def test_save_job_stores_tailoring_fields(self) -> None:
        body = JobSaveRequest(
            title="Python Backend Developer",
            company="Startup",
            location="Remote · Europe",
            url="https://example.com/jobs/save-1",
            description="Looking for Python FastAPI backend engineer.",
            source="Remotive",
        )
        saved = save_job_as_application(self.db, self.user_id, body)
        self.assertIsNotNone(saved)
        self.assertIsNotNone(saved.match_score)
        self.assertTrue(saved.matched_skills or saved.missing_skills)
        self.assertIsNotNone(saved.match_explanation)
        self.assertIsNotNone(saved.priority_score)

    def test_tailoring_insights_include_strengths(self) -> None:
        insights = build_tailoring_insights(
            title="Senior Python Engineer",
            description="Python FastAPI backend API development",
            tags=["python"],
            resume_skills=["Python", "FastAPI"],
            resume_text="Senior Python engineer",
        )
        self.assertGreaterEqual(insights.match_score or 0, 0)
        self.assertTrue(insights.strengths)
        self.assertTrue(insights.match_explanation)


class TestApplicationsSortedByPriority(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _make_session()
        self.user_id = _seed_user(self.db)
        app_repo.create_application(
            self.db,
            self.user_id,
            ApplicationCreate(
                company="Low",
                role="Role A",
                location="Remote",
                priority_score=40,
            ),
        )
        app_repo.create_application(
            self.db,
            self.user_id,
            ApplicationCreate(
                company="High",
                role="Role B",
                location="Remote · Slovakia",
                priority_score=92,
            ),
        )

    def tearDown(self) -> None:
        self.db.close()

    def test_list_sorted_by_priority_desc(self) -> None:
        apps = application_service.list_applications(self.db, self.user_id)
        self.assertEqual(apps[0].company, "High")
        self.assertEqual(apps[1].company, "Low")
