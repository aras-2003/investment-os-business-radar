"""Read-only source closure for the disabled ETFIQ finalizer upgrade."""

import argparse
import json

from scripts import etfiq_stage_release as stage
from scripts.release_evidence import SHA, digest, read_commit_file

PIN = "architecture/ETFIQ-STAGE-V2-SOURCES.json"
PIN_SHA256 = "818518c1b1fbbc164e3f1452e46afe3fd03e28024898f88ea7805813409352e9"
PREDECESSOR = "BR-C-ETFIQ-BATCHFINAL-01"
SUCCESSOR = "BR-C-ETFIQ-BATCHFINAL-02"
PROCESS = "C.ETFIQ.BATCHFINAL.001"


def candidate_digest(commit, read=read_commit_file):
    """Verify unchanged v1 pin, exact ledger successor and reversible source delta."""
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid ETFIQ commit")
    stage.candidate_digest(commit, read)
    raw = read(commit, PIN)
    if digest(raw) != PIN_SHA256:
        raise ValueError("ETFIQ v2 source pin drift")
    pin = json.loads(raw)
    ledger = json.loads(read(commit, "architecture/migrations.json"))["migrations"]
    by_id = {entry["id"]: entry for entry in ledger}
    if len(by_id) != len(ledger):
        raise ValueError("Duplicate migration identity")
    old, new = (by_id[identity] for identity in (PREDECESSOR, SUCCESSOR))
    if (
        pin["schema_version"] != 2
        or pin["package"] != stage.PACKAGE
        or pin["scope"] != "DISABLED_FINALIZER_UPGRADE_TEST_ONLY"
        or pin["predecessor_source_pin"]
        != {"path": stage.SOURCE_PIN, "sha256": stage.SOURCE_PIN_SHA256}
        or pin["delta"]
        != [{k: entry[k] for k in ("id", "path", "sha256", "version")} for entry in (old, new)]
        or any(
            entry["status"] != "TEST_ONLY" or entry["process_id"] != PROCESS
            for entry in (old, new)
        )
        or new["depends_on"] != [*old["depends_on"], PREDECESSOR]
    ):
        raise ValueError("Invalid ETFIQ v2 source closure")
    before, after = (read(commit, entry["path"]) for entry in (old, new))
    if digest(before) != old["sha256"] or digest(after) != new["sha256"]:
        raise ValueError("ETFIQ v2 artifact digest mismatch")
    anchor = b"::date>t.source_date"
    if (
        before.count(anchor) != 1
        or after
        != before.replace(b"CREATE FUNCTION", b"CREATE OR REPLACE FUNCTION", 1).replace(
            anchor, b"::date<>t.source_date"
        )
    ):
        raise ValueError("Unexpected ETFIQ v2 behavioral delta")
    return PIN_SHA256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    print(f"PASS: ETFIQ v2 source closure {candidate_digest(args.commit)}")
    print("TEST_ONLY: no deployment, activation or private target authorization")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
