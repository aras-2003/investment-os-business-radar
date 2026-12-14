"""Negative tests for the exact SEC rehearsal qualification."""

import unittest

from scripts.check_p03_sec_rehearsal import (
    FINALIZER,
    FIXTURES,
    GUARDS,
    ROOT,
    inspect_fixture,
    validate_fixture,
)


class SecRehearsalTest(unittest.TestCase):
    def test_exact_fixtures(self):
        for path in FIXTURES:
            with self.subTest(path=path):
                self.assertEqual(validate_fixture(path, (ROOT / path).read_bytes()), [])

    def test_changed_bytes_fail_closed(self):
        for path in FIXTURES:
            with self.subTest(path=path):
                self.assertTrue(validate_fixture(path, (ROOT / path).read_bytes() + b"\n"))

    def test_unknown_path(self):
        self.assertTrue(validate_fixture("other.sql", b""))

    def test_definer_rejected_even_without_digest_check(self):
        raw = (ROOT / FINALIZER).read_bytes().replace(b"SECURITY INVOKER", b"SECURITY DEFINER", 1)
        self.assertTrue(inspect_fixture(FINALIZER, raw))

    def test_extra_statement_rejected(self):
        raw = (ROOT / GUARDS).read_bytes() + b"\nSELECT 1;\n"
        self.assertTrue(inspect_fixture(GUARDS, raw))

    def test_trigger_target_rejected_even_without_digest_check(self):
        raw = (
            (ROOT / GUARDS)
            .read_bytes()
            .replace(
                b"ON p03_pkg_rehearsal.br_control_execution_v1\n",
                b"ON public.br_control_execution_v1\n",
            )
        )
        self.assertIn("SEC rehearsal trigger scope mismatch", inspect_fixture(GUARDS, raw))
