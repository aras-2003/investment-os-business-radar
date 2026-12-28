"""Synthetic failure-path regression for the protected manifest executor."""

import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, call, patch

from scripts import deploy_p07_dispatch_global_manifest as executor
from scripts.p07_dispatch_global_manifest_release import Prepared

PUBLIC = "a" * 40
PRIVATE = "b" * 40
PLAN = Prepared("baseline", "rehearsal", "install", "readback")
ENV = {"synthetic": "only"}
INITIAL = [call.public(PUBLIC), call.private(PRIVATE), call.sql(ENV, PLAN.baseline)]
REHEARSED = INITIAL + [call.sql(ENV, PLAN.rehearsal), call.sql(ENV, PLAN.baseline)]
BEFORE_INSTALL = REHEARSED + [call.public(PUBLIC), call.private(PRIVATE)]
INSTALLED = BEFORE_INSTALL + [call.sql(ENV, PLAN.install)]
READBACK = INSTALLED + [call.sql(ENV, PLAN.readback)]


class DispatchManifestExecutorTests(unittest.TestCase):
    def setUp(self):
        self.trace = Mock()
        for name, child in (("exact_main", "public"), ("exact_private_main", "private")):
            patcher = patch.object(executor, name, getattr(self.trace, child))
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_executor(self):
        executor.execute(ENV, PLAN, PUBLIC, PRIVATE, run=self.trace.sql)

    def assert_trace(self, expected, installations):
        self.assertEqual(self.trace.mock_calls, expected)
        self.assertEqual(self.trace.mock_calls.count(call.sql(ENV, PLAN.install)), installations)

    def assert_blocked(self, error, expected, installations, marker=None):
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaises(type(error)) as raised:
            self.run_executor()
        self.assertIs(raised.exception, error)
        self.assert_trace(expected, installations)
        if marker is not None:
            self.assertIn(marker, output.getvalue())

    def test_exact_success_order(self):
        self.run_executor()
        self.assert_trace(READBACK, 1)

    def test_initial_baseline_failure_prevents_writes(self):
        error = OSError("synthetic baseline failure")
        self.trace.sql.side_effect = [error]
        self.assert_blocked(error, INITIAL, 0)

    def test_rehearsal_failure_rechecks_baseline(self):
        error = OSError("synthetic rehearsal failure")
        self.trace.sql.side_effect = [None, error, None]
        self.assert_blocked(error, REHEARSED, 0)

    def test_post_rehearsal_baseline_failure_prevents_install(self):
        error = ValueError("synthetic predecessor drift")
        self.trace.sql.side_effect = [None, None, error]
        self.assert_blocked(error, REHEARSED, 0)

    def test_public_main_drift_prevents_install(self):
        error = ValueError("synthetic public drift")
        self.trace.public.side_effect = [None, error]
        self.assert_blocked(error, REHEARSED + [call.public(PUBLIC)], 0)

    def test_private_main_drift_prevents_install(self):
        error = ValueError("synthetic private drift")
        self.trace.private.side_effect = [None, error]
        self.assert_blocked(error, BEFORE_INSTALL, 0)

    def test_uncertain_commit_new_catalog_visible_no_retry(self):
        error = OSError("synthetic transport loss")
        self.trace.sql.side_effect = [None, None, None, error, None]
        self.assert_blocked(error, READBACK, 1, "new catalog present, receipt missing")

    def test_uncertain_commit_original_catalog_visible_no_retry(self):
        error = OSError("synthetic transport loss")
        self.trace.sql.side_effect = [None, None, None, error, ValueError("readback"), None]
        self.assert_blocked(
            error,
            READBACK + [call.sql(ENV, PLAN.baseline)],
            1,
            "original catalog verified; no retry",
        )

    def test_uncertain_commit_unknown_catalog_no_retry(self):
        error = OSError("synthetic transport loss")
        self.trace.sql.side_effect = [
            None,
            None,
            None,
            error,
            ValueError("readback"),
            ValueError("baseline"),
        ]
        self.assert_blocked(
            error, READBACK + [call.sql(ENV, PLAN.baseline)], 1, "catalog state unknown; reconcile"
        )

    def test_post_commit_readback_failure_no_retry(self):
        error = ValueError("synthetic post-commit readback failure")
        self.trace.sql.side_effect = [None, None, None, None, error]
        self.assert_blocked(error, READBACK, 1)


if __name__ == "__main__":
    unittest.main()
