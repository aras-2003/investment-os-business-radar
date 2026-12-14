"""Exact, package-scoped DOL replay admission; no generic runtime authority."""

import json

from scripts.dol_history_package import extend_scope
from scripts.release_evidence import digest, read_commit_file

VARIANT = "architecture/dol-history-release-variant-v1.json"
LEDGER = "architecture/migrations.json"
REGISTRY = "architecture/processes.json"
EXPECTED = json.loads(
    """{
  "id": "DOL_ONLY_V5_PLUS_HISTORY",
  "version": 1,
  "profile": "bounded_dol_history_protected_replay_v1",
  "status": "TEST_QUALIFIED_PROTECTED_RELEASE_ONLY",
  "baseline": {
    "migration_id": "BR-B-SHARED-05",
    "process_id": "B.SHARED.CAPTURE.001",
    "path": "business-radar/bronze/shared/capture_schema_v5.sql",
    "sha256": "7a4b7ceedb07a1085cc61d2b2b2142e52eb73834ae2a8b7f5fc5042d03a5223e"
  },
  "bronze": {
    "effect_id": "DOL_HISTORY_V1.BRONZE",
    "renderer": "scripts/dol_history_package.py:extend_scope",
    "sha256": "94353b3cf1c66eba7c6ec7e99a55142a6f282002a530c37e9c54095a073d4ab1",
    "depends_on": [
      "BR-B-SHARED-05"
    ],
    "profile": "DOL_CLAIMS_HISTORY_PDF_V1",
    "max_captures": 2,
    "max_bytes": 1010283
  },
  "silver": {
    "effect_id": "DOL_HISTORY_V1.SILVER",
    "artifact_id": "BR-S-DOL-HISTORY-01",
    "process_id": "S.DOL.HISTORY.001",
    "path": "business-radar/silver/dol/history_schema_v1.sql",
    "sha256": "03fe53cafd26e57eede9c5531849042f7d73757625f9f3daa4d43f63ca12c97e",
    "depends_on": [
      "DOL_HISTORY_V1.BRONZE"
    ],
    "max_rows": 108,
    "target_weeks": 103
  },
  "excluded_migrations": [
    "BR-B-SHARED-06",
    "BR-B-SHARED-07"
  ],
  "canonical_writes": 0,
  "network_calls": 0,
  "scheduler_changes": 0,
  "point_in_time_certified": false,
  "production_authorization": false
}"""
)


def validate_variant(commit, read_file=read_commit_file):
    """Bind the alternative edge to immutable ledger artifacts, not v7 execution."""
    variant = json.loads(read_file(commit, VARIANT))
    if variant != EXPECTED:
        raise ValueError("DOL_HISTORY_VARIANT_CONTRACT")
    ledger = json.loads(read_file(commit, LEDGER))["migrations"]
    for field, key in (("baseline", "migration_id"), ("silver", "artifact_id")):
        entry = variant[field]
        matches = [row for row in ledger if row["id"] == entry[key]]
        if len(matches) != 1:
            raise ValueError("DOL_HISTORY_VARIANT_LEDGER")
        row = matches[0]
        if (
            row["status"] != "TEST_ONLY"
            or any(row[k] != entry[k] for k in ("path", "sha256", "process_id"))
            or digest(read_file(commit, entry["path"])) != entry["sha256"]
        ):
            raise ValueError("DOL_HISTORY_VARIANT_LEDGER")
        if field == "silver" and row["depends_on"] != ["BR-B-SHARED-07"]:
            raise ValueError("DOL_HISTORY_VARIANT_HISTORICAL_EDGE")
    registry = json.loads(read_file(commit, REGISTRY))["processes"]
    for entry in (variant["baseline"], variant["silver"]):
        matches = [row for row in registry if row["id"] == entry["process_id"]]
        if len(matches) != 1 or matches[0]["status"] != "PILOT_NOT_CONNECTED":
            raise ValueError("DOL_HISTORY_VARIANT_REGISTRY")
    base = read_file(commit, variant["baseline"]["path"])
    scope = extend_scope(base).encode()
    if (
        digest(scope) != variant["bronze"]["sha256"]
        or b"ETFIQ_COMPUTED_PAGE_V1" in scope
    ):
        raise ValueError("DOL_HISTORY_VARIANT_RENDER")
    return variant
