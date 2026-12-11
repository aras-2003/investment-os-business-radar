import unittest

from scripts.write_ci_summary import GATES, evidence, render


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


    def test_evidence_records_pr_candidate_and_tested_merge_commit(self):
        candidate = "a" * 40
        checkout = "b" * 40
        self.results.update(
            CANDIDATE_SHA=candidate,
            GITHUB_SHA=checkout,
            GITHUB_RUN_ID="123",
            GITHUB_RUN_ATTEMPT="1",
            GITHUB_EVENT_NAME="pull_request",
        )
        payload = evidence(self.results, checkout)
        self.assertEqual(payload["bootstrap_decision"], "PASS")
        self.assertEqual(payload["commits"]["candidate_sha"], candidate)
        self.assertEqual(payload["commits"]["checkout_sha"], checkout)
        self.assertEqual(payload["production_release"], "BLOCKED")
        self.assertEqual(evidence(self.results, candidate)["bootstrap_decision"], "FAIL")

    def test_missing_identity_and_unknown_job_fail_closed(self):
        payload = evidence(self.results, "a" * 40)
        self.assertEqual(payload["bootstrap_decision"], "FAIL")
        self.assertEqual(payload["commits"], {})
        self.results["SQL"] = "private arbitrary input"
        self.assertEqual(evidence(self.results, "a" * 40)["prerequisite_jobs"]["SQL"], "missing")
