import io
import json
import unittest
import zipfile
from datetime import datetime, timezone

from scripts.deploy_nbp_cutover import DEPENDENCIES, REVIEW_ITEMS
from scripts.rebind_nbp_release_evidence import EvidenceError, rebind
from scripts.release_evidence import digest

BASE = "a" * 40
MAIN = "b" * 40
NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)


def build(commit, sql="SELECT 1;"):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("manifest.json", commit)
        archive.writestr("forward.sql", sql)
        archive.writestr("rollback.sql", "SELECT 2;")
    return output.getvalue()


class RebindTests(unittest.TestCase):
    def setUp(self):
        self.old = build(BASE)
        self.new = build(MAIN)
        self.document = {
            "schema_version": 1,
            "package": "NBP",
            "evidence": {
                "scope": "NBP_PRODUCTION_RELEASE_V1",
                "commit": BASE,
                "candidate_sha256": digest(self.old),
                "project_ref": "x" * 20,
                "legacy_md5": "c" * 32,
                "reviewed_at": NOW.isoformat(),
                "dependencies": dict.fromkeys(DEPENDENCIES, "d" * 32),
                "reviews": dict.fromkeys(REVIEW_ITEMS, "synthetic"),
                "managed_egress": {"commit_sha": BASE},
            },
        }

    def check(self, paths, new=None):
        current = new if new is not None else self.new
        return json.loads(
            rebind(
                json.dumps(self.document),
                MAIN,
                digest(current),
                NOW,
                paths=lambda *_: paths,
                build=lambda commit: self.old if commit == BASE else current,
            )
        )["evidence"]

    def test_unrelated_change_preserves_review_age(self):
        result = self.check({"tests/test_resolve_package_release.py"})
        self.assertEqual(result["reviewed_at"], NOW.isoformat())
        self.assertEqual(result["commit"], MAIN)
        self.assertEqual(result["managed_egress"]["commit_sha"], MAIN)
        self.assertEqual(result["dependencies"], self.document["evidence"]["dependencies"])

    def test_preceding_treasury_and_dol_merges_are_non_runtime_for_nbp(self):
        result = self.check(
            {
                "architecture/processes.json",
                "architecture/migrations.json",
                "business-radar/bronze/treasury/parse_snapshot_v1.sql",
            }
        )
        self.assertEqual(result["commit"], MAIN)

    def test_runtime_changes_require_review(self):
        with self.assertRaisesRegex(EvidenceError, "EVIDENCE_AFFECTED_SCOPE_CHANGED"):
            self.check({"scripts/deploy_nbp_cutover.py"})
        with self.assertRaisesRegex(EvidenceError, "EVIDENCE_SQL_CHANGED"):
            self.check(set(), build(MAIN, "SELECT 3;"))

    def test_stale_review_not_renewed(self):
        self.document["evidence"]["reviewed_at"] = "2026-12-10T00:00:00+00:00"
        with self.assertRaisesRegex(EvidenceError, "EVIDENCE_EXPIRED"):
            self.check(set())

    def test_invalid_json_and_wrong_baseline_artifact(self):
        with self.assertRaisesRegex(EvidenceError, "EVIDENCE_JSON_OR_ENVELOPE"):
            rebind("not json", MAIN, digest(self.new), NOW)
        self.document["evidence"]["candidate_sha256"] = "e" * 64
        with self.assertRaisesRegex(EvidenceError, "EVIDENCE_BASELINE_ARTIFACT_MISMATCH"):
            self.check(set())
