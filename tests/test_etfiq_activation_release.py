import json
import unittest
from unittest.mock import Mock, patch

from scripts import etfiq_activation_release as release
from scripts.deploy_etfiq_activation import execute
from scripts.release_evidence import digest

COMMIT = "a" * 40
PRIVATE = "b" * 40


class EtfiqActivationTests(unittest.TestCase):
    def setUp(self):
        self.live = {
            "candidate_sha256": release.CANDIDATE_SHA256,
            "environment": "TEST",
            "transport": "LIVE_HTTP",
            "timing_basis": "DATABASE_CLOCK",
            "calendar_basis": "NATURAL_SLOT",
            "prod_transfer_tick_sha256": release.TRANSFER_TICK_SHA256,
            "prod_transfer_permitted": True,
            "prod_batch_count": 0,
            "prod_transfer_verified_at": "2026-12-16T07:02:00+00:00",
            "proof_status": "OBSERVED_INTERNAL_EVIDENCE",
            "run_key": "AUTO-ETFIQ-20261216-0800",
            "dispatched_at": "2026-12-16T07:03:00+00:00",
            "receipt_finalized_at": "2026-12-16T07:08:00+00:00",
            "page_requests": 4,
            "receipts": 61,
            "valid_bindings": 61,
            "saved": 61,
            "no_new": 0,
            "failed": 0,
            "dr04_parity": True,
            "dr05_parity": True,
            "consumer_parity": True,
            "evidence_sha256": "a" * 64,
        }

    def test_live_gate(self):
        for changes in (
            {},
            {"transport": "SYNTHETIC"},
            {"prod_batch_count": 1},
            {"prod_transfer_permitted": False},
            {"run_key": "AUTO-ETFIQ-20261215-0800"},
            {"prod_transfer_verified_at": "2026-12-15T07:02:00+00:00"},
            {"prod_transfer_verified_at": "2026-12-16T07:04:00+00:00"},
            {"prod_transfer_tick_sha256": "0" * 64},
            {"receipt_finalized_at": "2026-12-16T07:13:01+00:00"},
            {"valid_bindings": 60},
            {"page_requests": 1},
            {"receipts": 1, "valid_bindings": 1, "saved": 1},
            {"receipts": 60, "valid_bindings": 60, "saved": 60},
            {"dr04_parity": False},
            {"consumer_parity": False},
            {"saved": 0, "failed": 61},
        ):
            raw = json.dumps(self.live | changes).encode()
            with self.subTest(changes=changes):
                if not changes:
                    release.validate_live(raw, digest(raw))
                else:
                    with self.assertRaises(ValueError):
                        release.validate_live(raw, digest(raw))

    def test_candidate_digest_mismatch(self):
        raw = json.dumps(self.live).encode()
        with self.assertRaises(ValueError):
            release.validate_live(raw, "0" * 64)

    def test_stop_does_not_require_live_evidence_or_execute_forward(self):
        proof = {
            "historical_silver_gold_12_of_12": True,
            "actual_config_missing_response_61_of_61": True,
            "safe_stop_drain_and_block": True,
            "legacy_health_audit_equal_except_checked_at": True,
            "health_sources": 9,
            "rollback_clean": True,
            "mandatory_flow_consumer_18_of_18": True,
            "exact_safe_tick_success_61_of_61": True,
            "single_day_transfer_guard": True,
            "test_disabled_route_installed": True,
        }
        files = {name: name.encode() for name in release.FILES}
        files["qualification.json"] = json.dumps(
            {
                "scope": "ETFIQ_ACTIVATION_PRELIVE_TEST_ONLY",
                "prior_evidence": proof,
                "transfer_warsaw_date": release.TRANSFER_DATE,
                "transfer_tick_sha256": release.TRANSFER_TICK_SHA256,
            }
        ).encode()
        manifest = {
            "schema_version": 1,
            "scope": "ETFIQ_ACTIVATION_AND_STOP_V1",
            "files": {name: digest(raw) for name, raw in files.items()},
        }
        files["manifest.json"] = json.dumps(manifest).encode()
        read = Mock(side_effect=lambda private, name: files[name])
        with patch.object(release, "CANDIDATE_SHA256", digest(files["manifest.json"])):
            body, readback = release.prepare(PRIVATE, release.STOP, {}, read)
            self.assertIn("stop.sql", body)
            self.assertIn("stop-verification.sql", readback)
            self.assertNotIn("forward-draft.sql", body)
            self.assertNotIn((PRIVATE, release.LIVE), [x.args for x in read.call_args_list])
            for package, action, check in (
                (release.TRANSFER, "transfer.sql", "transfer-verification.sql"),
                (release.RESTORE, "restore.sql", "restore-verification.sql"),
            ):
                body, readback = release.prepare(PRIVATE, package, {}, read)
                self.assertIn(action, body)
                self.assertIn(check, readback)
                self.assertNotIn("forward-draft.sql", body)
                self.assertNotIn((PRIVATE, release.LIVE), [x.args for x in read.call_args_list])
            with self.assertRaises(KeyError):
                release.prepare(PRIVATE, release.ACTIVATION, {}, read)

    def test_executor_rehearsal_failure_blocks_commit(self):
        run, before = Mock(side_effect=ValueError("drift")), Mock()
        with (
            patch("scripts.deploy_etfiq_activation.exact_main"),
            patch("scripts.deploy_etfiq_activation.exact_private_main"),
            self.assertRaises(ValueError),
        ):
            execute({}, "BEGIN;\n", "READBACK", COMMIT, PRIVATE, before, run)
        run.assert_called_once()
        before.assert_not_called()
