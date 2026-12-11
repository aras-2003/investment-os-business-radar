import unittest

from scripts.write_ci_summary import GATES, render


class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.results = {key: "success" for key, _, _ in GATES}

    def test_green_bootstrap_still_blocks_release(self):
        report, failed = render(self.results)
        self.assertFalse(failed)
        self.assertIn("Production release: BLOCKED", report)

    def test_failed_gate(self):
        self.results["SQL"] = "failure"
        self.assertTrue(render(self.results)[1])

    def test_skipped_gate(self):
        self.results["DATABASE"] = "skipped"
        self.assertTrue(render(self.results)[1])

    def test_missing_gate(self):
        del self.results["QUALITY"]
        self.assertTrue(render(self.results)[1])
