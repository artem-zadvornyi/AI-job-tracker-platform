"""HTML cleanup tests."""

from __future__ import annotations

import unittest

from app.services.job_providers.text_cleanup import clean_html_text, short_description


class TestTextCleanup(unittest.TestCase):
    def test_strips_tags_and_entities(self) -> None:
        raw = "<p>Build&nbsp;APIs with <strong>Python</strong></p><div>&amp; Django</div>"
        plain = clean_html_text(raw)
        self.assertNotIn("<p>", plain)
        self.assertNotIn("&nbsp;", plain)
        self.assertIn("Python", plain)
        self.assertIn("&", plain)  # decoded ampersand
        self.assertIn("Django", plain)

    def test_short_description_truncates_on_word_boundary(self) -> None:
        raw = "<p>" + ("word " * 80) + "</p>"
        preview = short_description(raw, limit=50)
        self.assertLessEqual(len(preview), 52)
        self.assertTrue(preview.endswith("…"))


if __name__ == "__main__":
    unittest.main()
