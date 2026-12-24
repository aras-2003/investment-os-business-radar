import copy
import unittest
from datetime import date

from scripts.p07_acceptance import compare_delivery, compare_manifest

DAY = date(2026, 1, 6)
T = "2026-01-06T07:27:00+00:00"


def archive():
    return {
        "report_id": "BRIEF-20260106",
        "archive_run_key": "AUTO-RADAR-20260106-0800",
        "archive_as_of": T,
        "archived_at": "2026-01-06T07:28:00+00:00",
        "archive_sha256": "a" * 64,
        "page_id": "synthetic-page",
        "models": [
            {"code": f"DR{i:02}", "status": "UNAVAILABLE", "strict_score": None, "coverage": "0"}
            for i in range(1, 11)
        ],
    }


def run():
    return {
        "run_id": "synthetic-run",
        "artifact_run_id": "synthetic-run",
        "recorded_status": "completed",
        "artifact_truncated": False,
        "scheduled_for": "2026-01-06T07:30:00+00:00",
        "started_at": T,
        "completed_at": "2026-01-06T07:31:00+00:00",
    }


def snapshot():
    return {
        "capture_mode": "PRE_DISPATCH",
        "payload_sha256": "b" * 64,
        "slot_at": "2026-01-06T07:00:00+00:00",
        "captured_at": "2026-01-06T07:01:00+00:00",
        "dispatch_at": "2026-01-06T07:02:00+00:00",
        "cutoff_at": T,
        "scope": [{"occurrence_id": 1}, {"occurrence_id": 2}],
    }


def ledger():
    item = archive()
    return {
        **item,
        "phase": "READBACK_VERIFIED",
        "notion_page_id": item["page_id"],
        "readback_at": "2026-01-06T07:30:00+00:00",
    }


class DeliveryTests(unittest.TestCase):
    def check(self, notion=None, chat=None, metadata=None, phase="READBACK_VERIFIED"):
        expected = archive()
        entry = ledger() if phase else None
        return compare_delivery(DAY, expected, notion, chat, metadata, entry)

    def test_artifacts_match_but_user_receipt_not_inferred(self):
        result = self.check(archive(), archive(), run())
        self.assertEqual(result["content_correlation"], "MATCH")
        self.assertFalse(result["end_to_end_verified"])
        self.assertEqual(result["chat_receipt"], "UNVERIFIED")

    def test_no_ledger_no_match(self):
        self.assertEqual(
            self.check(archive(), archive(), run(), None)["content_correlation"], "INCOMPLETE"
        )

    def test_wrong_ledger_page(self):
        entry = ledger()
        entry["notion_page_id"] = "other"
        result = compare_delivery(DAY, archive(), archive(), archive(), run(), entry)
        self.assertEqual(result["ledger"], "IDENTITY_MISMATCH")
        self.assertEqual(result["content_correlation"], "INCOMPLETE")

    def test_wrong_schedule(self):
        metadata = run()
        metadata["scheduled_for"] = "2026-01-06T12:30:00+00:00"
        self.assertEqual(
            self.check(archive(), archive(), metadata)["automation"], "WRONG_NOMINAL_SCHEDULE"
        )

    def test_wrong_digest(self):
        chat = archive()
        chat["archive_sha256"] = "c" * 64
        self.assertEqual(self.check(archive(), chat, run())["chat_artifact"], "IDENTITY_MISMATCH")

    def test_wrong_model_set(self):
        chat = archive()
        chat["models"][0] = copy.deepcopy(chat["models"][1])
        self.assertEqual(self.check(archive(), chat, run())["chat_artifact"], "INVALID_EVIDENCE")

    def test_changed_model_value(self):
        chat = archive()
        chat["models"][0]["coverage"] = "100"
        self.assertEqual(self.check(archive(), chat, run())["chat_artifact"], "MODEL_MISMATCH")

    def test_correlates_same_instant_across_timezones(self):
        chat = archive()
        chat["archive_as_of"] = "2026-01-06T08:27:00+01:00"
        self.assertEqual(self.check(archive(), chat, run())["chat_artifact"], "MATCH")

    def test_truncated_chat_not_correlated(self):
        metadata = run()
        metadata["artifact_truncated"] = True
        self.assertEqual(self.check(archive(), archive(), metadata)["automation"], "UNVERIFIED")

    def test_previous_day_completed_not_natural(self):
        metadata = run()
        metadata["scheduled_for"] = "2026-01-05T07:30:00+00:00"
        self.assertEqual(self.check(archive(), archive(), metadata)["automation"], "WRONG_DAY")

    def test_wrong_result_run(self):
        metadata = run()
        metadata["artifact_run_id"] = "other"
        self.assertEqual(
            self.check(archive(), archive(), metadata)["automation"], "RUN_ID_MISMATCH"
        )

    def test_completed_before_archive(self):
        metadata = run()
        metadata["completed_at"] = T
        self.assertEqual(
            self.check(archive(), archive(), metadata)["automation"], "TIME_ORDER_MISMATCH"
        )


class ManifestTests(unittest.TestCase):
    def test_shadow_never_promoted(self):
        doc = snapshot()
        doc["capture_mode"] = "SHADOW_PREVIEW_ONLY"
        self.assertEqual(compare_manifest(doc, [])["scope_state"], "NO_CONTEMPORANEOUS_CAPTURE")

    def test_exact_scope_not_full_verification(self):
        result = compare_manifest(
            snapshot(),
            [
                {"occurrence_id": 1, "status": "RESOLVED"},
                {"occurrence_id": 2, "status": "RESOLVED"},
            ],
        )
        self.assertEqual(result["scope_state"], "STRUCTURAL_MATCH")
        self.assertFalse(result["full_due_cycle_verified"])

    def test_equal_counts_wrong_set(self):
        result = compare_manifest(
            snapshot(),
            [
                {"occurrence_id": 1, "status": "RESOLVED"},
                {"occurrence_id": 3, "status": "RESOLVED"},
            ],
        )
        self.assertEqual(result["scope_state"], "SCOPE_MISMATCH")
        self.assertEqual((result["missing"], result["unexpected"]), ([2], [3]))

    def test_duplicate_disposition(self):
        self.assertEqual(
            compare_manifest(
                snapshot(),
                [
                    {"occurrence_id": 1, "status": "RESOLVED"},
                    {"occurrence_id": 1, "status": "RESOLVED"},
                ],
            )["scope_state"],
            "INVALID_EVIDENCE",
        )

    def test_failure_is_accounted_but_unresolved(self):
        result = compare_manifest(
            snapshot(),
            [
                {"occurrence_id": 1, "status": "RESOLVED"},
                {"occurrence_id": 2, "status": "FAILED"},
            ],
        )
        self.assertEqual(result["scope_state"], "ACCOUNTED_WITH_GAPS")
        self.assertEqual(result["unresolved"], [2])

    def test_empty_scope_needs_evidence(self):
        doc = snapshot()
        doc["scope"] = []
        self.assertEqual(compare_manifest(doc, [])["scope_state"], "INVALID_EVIDENCE")

    def test_after_dispatch_snapshot_rejected(self):
        doc = snapshot()
        doc["captured_at"] = T
        self.assertEqual(compare_manifest(doc, [])["scope_state"], "INVALID_EVIDENCE")


if __name__ == "__main__":
    unittest.main()
