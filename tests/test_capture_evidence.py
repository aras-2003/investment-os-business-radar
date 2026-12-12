import copy
import json
import unittest
from pathlib import Path

from scripts.check_bronze_pilot import EVIDENCE, EVIDENCE_IDENTITY, validate
from scripts.check_quality import allowed_bootstrap_path
from scripts.check_sql_style import canonical_body, normalize_body

ROOT = Path(__file__).resolve().parents[1]
SQL = (ROOT / EVIDENCE).read_text()
REGISTRY = json.loads((ROOT / "architecture/processes.json").read_text())


def check(sql=SQL, registry=REGISTRY):
    return validate(
        sql, registry, pilot=EVIDENCE, identity=EVIDENCE_IDENTITY, process_id="B.NBP.EVIDENCE.006"
    )


class CaptureEvidenceTests(unittest.TestCase):
    def test_canonical_public_source(self):
        self.maxDiff = None
        body = SQL.split("$$")[1]
        self.assertMultiLineEqual(normalize_body(body), canonical_body(body))

    def test_exact_source(self):
        self.assertEqual(check(), [])

    def test_unqualified_call(self):
        self.assertTrue(
            check(SQL.replace("investment_os_internal.br_bronze_nbp_capture_hash_v1", "md5"))
        )

    def test_network_call(self):
        self.assertTrue(
            check(
                SQL.replace("investment_os_internal.br_bronze_nbp_capture_hash_v1", "net.http_get")
            )
        )

    def test_missing_dependency(self):
        registry = copy.deepcopy(REGISTRY)
        next(row for row in registry["processes"] if row["source"] == EVIDENCE)["depends_on"] = []
        self.assertTrue(check(registry=registry))

    def test_exact_path(self):
        self.assertTrue(allowed_bootstrap_path(EVIDENCE))
        self.assertFalse(allowed_bootstrap_path("business-radar/bronze/nbp/other.sql"))
