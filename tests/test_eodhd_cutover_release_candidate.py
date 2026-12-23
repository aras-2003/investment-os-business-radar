"""Failure boundaries for the unregistered P01 cutover executor candidate."""

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from scripts import eodhd_cutover_release_candidate as candidate

NOW = datetime(2026, 12, 21, 12, tzinfo=timezone.utc)
COMMIT = "a" * 40
CANDIDATE = "b" * 64
RECEIPT = "c" * 64
PLAN = SimpleNamespace(forward="BEGIN;\n-- FORWARD\n", inverse="-- INVERSE\n")


def evidence():
    return {
        "scope": candidate.SCOPE,
        "action": "ACTIVATE",
        "private_stage_status": "ISOLATED_COPY_HOSTED_VAULT_PASS",
        "quota_probe_status": "EXACT_HOSTED_PROD_PROBE_LIFECYCLE_TEST_PASS",
        "prod_account_window_attested": True,
        "commit": COMMIT,
        "candidate_sha256": CANDIDATE,
        "project_ref": "a" * 20,
        "test_project_ref": "b" * 20,
        "test_status": "EXACT_HOSTED_FORWARD_INVERSE_PASS",
        "post_capture_status": "HOSTED_HOLD_AND_LEGACY_RETURN_PASS",
        "real_capture_status": "EIGHT_CAPTURE_SILVER_HOLD_PASS",
        "emergency_stop_status": "HOSTED_EIGHT_REQUESTED_FAILED_STOP_PASS",
        "real_capture_receipt": "1" * 64,
        "gateway_status": "REAL_GATEWAY_VERIFIED",
        "retention_status": "EIGHT_APPROVED",
        "baseline": "c" * 64,
        "receipt": "d" * 64,
        "cron": "e" * 64,
        "input_pin": "f" * 64,
        "reviewed_at": NOW.isoformat(),
        "reviews": dict.fromkeys(candidate.REVIEWS, "reviewed-reference"),
    }


def quota():
    return {
        "quota_observed_at": NOW.isoformat(),
        "quota_counter_day": "2026-12-21",
        "quota_status": "ACCOUNT_QUOTA_OBSERVED",
        "quota_limit": 20,
        "quota_reported_used": 2,
        "local_reserved_today": 2,
        "other_clients_quiesced": True,
    }


class CutoverReleaseCandidateTest(unittest.TestCase):
    def test_candidate_identity_binds_source_bytes_and_commit(self):
        sources = dict.fromkeys(candidate.SOURCES, b"synthetic-source")
        expected = candidate.candidate_digest(COMMIT, read=lambda _commit, path: sources[path])
        changed = sources | {candidate.SOURCES[0]: b"modified-source"}
        self.assertNotEqual(
            expected, candidate.candidate_digest(COMMIT, read=lambda _commit, path: changed[path])
        )
        self.assertNotEqual(
            expected, candidate.candidate_digest("b" * 40, read=lambda _commit, path: sources[path])
        )

    def test_evidence_fails_closed(self):
        identity = candidate.release_identity(evidence())
        candidate.validate_evidence(evidence(), COMMIT, CANDIDATE, identity, NOW)
        invalid = [
            {"test_status": "SYNTHETIC_PASS"},
            {"private_stage_status": "NOT_TESTED"},
            {"quota_probe_status": "NOT_TESTED"},
            {"prod_account_window_attested": False},
            {"action": "RETURN_LEGACY"},
            {"gateway_status": "SHAPE_ONLY"},
            {"post_capture_status": "NOT_TESTED"},
            {"real_capture_status": "SYNTHETIC_PASS"},
            {"emergency_stop_status": "SYNTHETIC_PASS"},
            {"real_capture_receipt": "not-a-hash"},
            {"test_project_ref": "a" * 20},
            {"input_pin": "not-a-hash"},
            {"quota_reported_used": 1},
            {"reviews": {}},
        ]
        for change in invalid:
            with self.subTest(change=change), self.assertRaises((ValueError, KeyError)):
                changed = evidence() | change
                candidate.validate_evidence(
                    changed, COMMIT, CANDIDATE, candidate.release_identity(changed), NOW
                )

    def test_public_executor_requires_evidence(self):
        with self.assertRaises(TypeError):
            candidate.execute_candidate(
                PLAN,
                authorize=lambda _identity: self.fail("must not authorize"),
                read_quota=quota,
                clock=lambda: NOW,
                run=lambda _sql: self.fail("must not run SQL"),
                before_commit=lambda: self.fail("must not commit"),
            )

    def test_quota_fails_closed(self):
        candidate.validate_live_quota(quota(), NOW)
        invalid = [
            {"quota_reported_used": 3},
            {"local_reserved_today": 3},
            {"quota_limit": 15, "quota_reported_used": 0, "local_reserved_today": 0},
            {"quota_reported_used": True},
            {"quota_counter_day": "2026-12-22"},
            {"other_clients_quiesced": False},
            {"quota_observed_at": (NOW - timedelta(seconds=121)).isoformat()},
        ]
        for change in invalid:
            with self.subTest(change=change), self.assertRaises((ValueError, KeyError)):
                candidate.validate_live_quota(quota() | change, NOW)

    def test_lazy_reset_never_overrides_local_reservations(self):
        changed = quota() | {"quota_counter_day": "2026-12-20", "quota_reported_used": 20}
        candidate.validate_live_quota(changed, NOW)
        changed["local_reserved_today"] = 5
        with self.assertRaisesRegex(ValueError, "quota"):
            candidate.validate_live_quota(changed, NOW)

    def test_quota_observation_cannot_cross_utc_midnight(self):
        midnight = datetime(2026, 12, 22, 0, 0, 30, tzinfo=timezone.utc)
        changed = quota() | {"quota_observed_at": (midnight - timedelta(seconds=60)).isoformat()}
        with self.assertRaisesRegex(ValueError, "quota"):
            candidate.validate_live_quota(changed, midnight)

    def test_approval_is_bound_to_all_private_inputs(self):
        original = evidence()
        changed = original | {"input_pin": "0" * 64}
        with self.assertRaisesRegex(ValueError, "identity"):
            candidate.validate_evidence(
                changed, COMMIT, CANDIDATE, candidate.release_identity(original), NOW
            )

    def test_rehearsals_precede_authorized_commit_and_readback(self):
        calls = []
        markers = []

        def run(sql):
            calls.append(sql)
            return RECEIPT

        result = candidate._execute_candidate(
            PLAN,
            authorize=lambda _identity: True,
            read_quota=quota,
            clock=lambda: NOW,
            run=run,
            before_commit=lambda: markers.append("write"),
        )
        self.assertEqual(result, RECEIPT)
        self.assertEqual(markers, ["write"])
        self.assertEqual(len(calls), 4)
        self.assertIn("ROLLBACK;", calls[0])
        self.assertIn("-- INVERSE", calls[1])
        self.assertIn("ROLLBACK;", calls[1])
        self.assertIn("COMMIT;", calls[2])
        self.assertIn("LOCK TABLE investment_os_internal.eodhd_quota_daily", calls[2])
        self.assertIn("P01_QUOTA_DRIFT", calls[2])
        self.assertIn("IS DISTINCT FROM 2", calls[2])
        self.assertIn("INTERVAL '120 seconds'", calls[2])
        self.assertIn(NOW.isoformat(), calls[2])
        self.assertIn("BEGIN READ ONLY;", calls[3])

    def test_inverse_drift_or_expired_approval_never_commits(self):
        for mode in ("inverse", "approval"):
            calls = []
            approvals = iter([True, mode != "approval"])
            writes = []

            def run(sql):
                calls.append(sql)
                return "d" * 64 if mode == "inverse" and len(calls) == 2 else RECEIPT

            with self.subTest(mode=mode), self.assertRaises(ValueError):
                candidate._execute_candidate(
                    PLAN,
                    authorize=lambda _identity: next(approvals),
                    read_quota=quota,
                    clock=lambda: NOW,
                    run=run,
                    before_commit=lambda: writes.append(True),
                )
            self.assertFalse(writes)
            self.assertFalse(any("COMMIT;" in sql for sql in calls))

    def test_uncertain_commit_is_not_retried(self):
        calls = []
        writes = []

        def run(sql):
            calls.append(sql)
            if "COMMIT;" in sql:
                raise TimeoutError("synthetic")
            return RECEIPT

        with self.assertRaises(TimeoutError):
            candidate._execute_candidate(
                PLAN,
                authorize=lambda _identity: True,
                read_quota=quota,
                clock=lambda: NOW,
                run=run,
                before_commit=lambda: writes.append(True),
            )
        self.assertEqual(writes, [True])
        self.assertEqual(sum("COMMIT;" in sql for sql in calls), 1)

    def test_quota_is_checked_after_reauthorization_before_commit(self):
        calls = []
        sequence = []

        def authorize(_identity):
            sequence.append("authorize")
            return True

        def read_quota():
            sequence.append("quota")
            return quota() | {"local_reserved_today": 20}

        def run(sql):
            calls.append(sql)
            return RECEIPT

        with self.assertRaisesRegex(ValueError, "quota"):
            candidate._execute_candidate(
                PLAN,
                authorize=authorize,
                read_quota=read_quota,
                clock=lambda: NOW,
                run=run,
                before_commit=lambda: sequence.append("commit"),
            )
        self.assertEqual(sequence, ["authorize", "authorize", "quota"])
        self.assertFalse(any("COMMIT;" in sql for sql in calls))

    def test_authorization_binds_both_sql_statements_and_snapshots_plan(self):
        plan = SimpleNamespace(forward=PLAN.forward, inverse=PLAN.inverse)
        identities = []
        calls = []

        def authorize(identity):
            identities.append(identity)
            plan.forward = "BEGIN;\n-- MUTATED\n"
            return True

        def run(sql):
            calls.append(sql)
            return RECEIPT

        candidate._execute_candidate(
            plan,
            authorize=authorize,
            read_quota=quota,
            clock=lambda: NOW,
            run=run,
            before_commit=lambda: None,
        )
        expected = candidate.plan_identity(PLAN.forward, PLAN.inverse)
        self.assertEqual(identities, [expected, expected])
        self.assertNotEqual(expected, candidate.plan_identity(PLAN.forward, PLAN.inverse + "x"))
        self.assertFalse(any("-- MUTATED" in sql for sql in calls))

    def test_evidence_bound_execution_rejects_unqualified_evidence_before_sql(self):
        sources = dict.fromkeys(candidate.SOURCES, b"synthetic-source")

        def read(_commit, path):
            return sources[path]

        current = evidence() | {"candidate_sha256": candidate.candidate_digest(COMMIT, read=read)}
        approvals = []
        calls = []

        def authorize(identity):
            approvals.append(identity)
            return True

        def run(sql):
            calls.append(sql)
            return RECEIPT

        kwargs = dict(
            commit=COMMIT,
            authorize=authorize,
            read_quota=quota,
            clock=lambda: NOW,
            run=run,
            before_commit=lambda: None,
            read=read,
        )
        with self.assertRaises(ValueError):
            candidate.execute_candidate(
                PLAN, evidence=current | {"gateway_status": "SHAPE_ONLY"}, **kwargs
            )
        self.assertEqual(calls, [])
        candidate.execute_candidate(PLAN, evidence=current, **kwargs)
        self.assertEqual(len(approvals), 2)
        self.assertEqual(approvals[0], approvals[1])
        self.assertNotEqual(approvals[0], candidate.plan_identity(PLAN.forward, PLAN.inverse))

    def test_expired_evidence_after_rehearsals_never_commits(self):
        sources = dict.fromkeys(candidate.SOURCES, b"synthetic-source")

        def read(_commit, path):
            return sources[path]

        current = evidence() | {"candidate_sha256": candidate.candidate_digest(COMMIT, read=read)}
        times = iter((NOW, NOW + timedelta(hours=25)))
        calls = []

        def run(sql):
            calls.append(sql)
            return RECEIPT

        with self.assertRaisesRegex(ValueError, "freshness"):
            candidate.execute_candidate(
                PLAN,
                evidence=current,
                commit=COMMIT,
                authorize=lambda _identity: True,
                read_quota=quota,
                clock=lambda: next(times),
                run=run,
                before_commit=lambda: self.fail("must not commit"),
                read=read,
            )
        self.assertEqual(len(calls), 2)
        self.assertFalse(any("COMMIT;" in sql for sql in calls))


if __name__ == "__main__":
    unittest.main()
