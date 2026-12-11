import unittest

from scripts.check_readability import check_text


class ReadabilityTests(unittest.TestCase):
    def test_readable(self):
        self.assertEqual(check_text("example.sql", b"SELECT 1;\n"), [])

    def test_minified(self):
        self.assertIn(
            "SQL line exceeds 120 characters", check_text("example.sql", b"x" * 121 + b"\n")
        )

    def test_tab(self):
        self.assertIn("Tabs in source", check_text("example.sql", b"\tSELECT 1;\n"))

    def test_crlf(self):
        self.assertIn("Use LF line endings", check_text("example.py", b"x = 1\r\n"))

    def test_trailing_whitespace(self):
        self.assertIn("Trailing whitespace", check_text("example.py", b"x = 1 \n"))

    def test_missing_newline(self):
        self.assertIn("Missing final newline", check_text("example.sql", b"SELECT 1;"))

    def test_invalid_utf8(self):
        self.assertIn("Non-UTF-8 text", check_text("example.sql", b"\xff"))
