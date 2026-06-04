"""Database migration helper tests (boolean defaults per dialect)."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from app.db import add_boolean_column_sql, boolean_default_sql, is_postgres_engine


class TestBooleanMigrationHelpers(unittest.TestCase):
    def test_is_postgres_engine(self) -> None:
        with patch("app.db.engine") as mock_engine:
            mock_engine.dialect.name = "postgresql"
            self.assertTrue(is_postgres_engine())
            mock_engine.dialect.name = "sqlite"
            self.assertFalse(is_postgres_engine())

    def test_boolean_default_sql_postgres(self) -> None:
        with patch("app.db.is_postgres_engine", return_value=True):
            self.assertEqual(boolean_default_sql(False), "false")
            self.assertEqual(boolean_default_sql(True), "true")

    def test_boolean_default_sql_sqlite(self) -> None:
        with patch("app.db.is_postgres_engine", return_value=False):
            self.assertEqual(boolean_default_sql(False), "0")
            self.assertEqual(boolean_default_sql(True), "1")

    def test_add_boolean_column_sql_postgres(self) -> None:
        with patch("app.db.is_postgres_engine", return_value=True):
            sql = add_boolean_column_sql("applications", "auto_saved", default=False)
        self.assertIn("DEFAULT false", sql)
        self.assertNotIn("DEFAULT 0", sql)

    def test_add_boolean_column_sql_sqlite(self) -> None:
        with patch("app.db.is_postgres_engine", return_value=False):
            sql = add_boolean_column_sql("job_alerts", "auto_save_enabled", default=False)
        self.assertIn("DEFAULT 0", sql)
        self.assertNotIn("DEFAULT false", sql)

    def test_add_boolean_column_sql_job_alerts_enabled(self) -> None:
        with patch("app.db.is_postgres_engine", return_value=True):
            sql = add_boolean_column_sql("job_alerts", "auto_save_enabled", default=False)
        self.assertEqual(
            sql,
            "ALTER TABLE job_alerts ADD COLUMN auto_save_enabled BOOLEAN NOT NULL DEFAULT false",
        )


if __name__ == "__main__":
    unittest.main()
