"""Alert preview and history schema tests."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models.user import User
from app.schemas.alert import JobAlertCreate
from app.services.alert_preview_service import preview_alert


def _make_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    return Session()


class TestAlertPreview(unittest.TestCase):
    def setUp(self) -> None:
        self.db = _make_session()
        user = User(email="preview@example.com", hashed_password="hash", full_name="Preview")
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        self.user_id = user.id

    def tearDown(self) -> None:
        self.db.close()

    @patch("app.services.alert_preview_service.job_search_service.search_jobs")
    @patch("app.services.alert_preview_service.job_match_service.attach_resume_matches")
    def test_preview_returns_count_and_samples(self, mock_attach, mock_search) -> None:
        from app.schemas.job import JobSearchResult

        jobs = [
            JobSearchResult(
                id=f"j{i}",
                title=f"Role {i}",
                company="Co",
                location="Remote",
                source="Test",
                url=f"https://example.com/{i}",
                description="Python",
            )
            for i in range(5)
        ]
        mock_response = MagicMock()
        mock_response.results = jobs
        mock_response.relevance_by_url = {}
        mock_search.return_value = mock_response
        mock_attach.return_value = jobs

        payload = JobAlertCreate(name="Python", keywords=["python"])
        result = preview_alert(self.db, self.user_id, payload)

        self.assertEqual(result.estimated_count, 5)
        self.assertEqual(len(result.sample_jobs), 3)


if __name__ == "__main__":
    unittest.main()
