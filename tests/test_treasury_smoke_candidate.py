import json
import unittest

from scripts.treasury_smoke_candidate import (
    candidate_digest,
    execution_id,
    make_dispatch,
    make_finalize,
    make_readback,
    terminal_status,
    validate_readback,
)

COMMIT = "a" * 40
ID = "00000000-0000-4000-8000-000000000001"


class TreasurySmokeCandidateTests(unittest.TestCase):
    def test_scoped_transaction(self):
        dispatch = make_dispatch(COMMIT)
        self.assertTrue(dispatch.startswith("BEGIN;"))
        self.assertTrue(dispatch.endswith("COMMIT;\n"))
        self.assertEqual(dispatch.count("PERFORM vault.update_secret"), 2)
        self.assertEqual(dispatch.count("outcome := investment_os_internal.br_control_dispatch"), 1)
        self.assertNotIn("cron.alter_job", dispatch)
        self.assertIn("AND active)", dispatch)
        self.assertIn("br_control_nbp_daily_route_v1", dispatch)
        self.assertIn("WHERE state='REQUESTED' OR process_id='B.TREASURY.CAPTURE.001'", dispatch)
        self.assertIn("AND transport_kind='EDGE_CLAIM'", make_finalize())
        self.assertIn("vault.update_secret(route_id,raw_cfg)", dispatch)
        self.assertNotIn("br_control_tick_v1();", make_finalize().split("DO $bind$")[1])
        self.assertNotIn("vault.update_secret", make_finalize())
        self.assertNotIn("vault.update_secret", make_readback())
        self.assertTrue(make_readback().startswith("BEGIN READ ONLY;"))
        self.assertEqual(len(candidate_digest(COMMIT)), 64)

    def test_result_binding(self):
        self.assertEqual(execution_id("safe-prefix\n" + ID), ID)
        self.assertEqual(terminal_status("safe-prefix\nPENDING"), "PENDING")
        with self.assertRaises(ValueError):
            terminal_status("REQUESTED")
        row = {
            "execution_id": ID,
            "state": "SUCCEEDED",
            "claimed": True,
            "reason": None,
            "capture_id": ID,
            "capture_digest_ok": True,
            "capture_bytes": 100,
            "source_profile": "US_TREASURY_STATIC",
        }
        self.assertEqual(validate_readback(json.dumps(row), ID), row)
        for change in (
            {"claimed": False},
            {"capture_digest_ok": False},
            {"state": "FAILED"},
            {"capture_bytes": 0},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_readback(json.dumps(row | change), ID)
