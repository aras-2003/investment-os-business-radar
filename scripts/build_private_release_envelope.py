"""Build the common private evidence envelope from an actual reviewed record.

Run privately, never upload its output to public CI or Git. Does not approve a release.
"""

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from scripts.release_packages import require_package, unwrap_evidence


def build(package, record, commit, candidate):
    require_package(package)
    envelope = {"schema_version": 1, "package": package, "evidence": record}
    raw = json.dumps(envelope, indent=2, sort_keys=True) + "\n"
    evidence = unwrap_evidence(raw, package, commit, candidate)
    if package == "NBP":
        from scripts.deploy_nbp_cutover import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    elif package == "BLS":
        from scripts.deploy_bls_cutover import validate_evidence

        validate_evidence(
            evidence, commit, evidence["private_commit"], candidate, datetime.now(timezone.utc)
        )
    elif package == "NBP_DAILY_CORE":
        from scripts.nbp_daily_core_release import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    elif package == "BLS_CURRENT_ACTIVATION":
        from scripts.bls_current_activation_release import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    elif package == "NBP_DAILY_ACTIVATION":
        from scripts.nbp_daily_activation_release import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    elif package == "BRONZE_SCOPE_V5":
        from scripts.bronze_scope_v5_release import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    elif package == "BRONZE":
        from scripts.shared_bronze_release import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    elif package == "BLS_HISTORY":
        from scripts.bls_history_replay import SPEC, validate_evidence
        from scripts.release_evidence import read_commit_file

        spec = json.loads(read_commit_file(commit, SPEC))
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc), spec)
    elif package == "BLS_SILVER":
        from scripts.bls_history_replay import SPEC
        from scripts.bls_silver_release import validate_evidence
        from scripts.release_evidence import read_commit_file

        spec = json.loads(read_commit_file(commit, SPEC))
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc), spec)
    elif package == "BLS_GOLD":
        from scripts.bls_gold_release import validate_evidence
        from scripts.bls_history_replay import SPEC
        from scripts.release_evidence import read_commit_file

        spec = json.loads(read_commit_file(commit, SPEC))
        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc), spec)
    elif package == "SHARED_FINALIZER":
        from scripts.shared_finalizer_release import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    elif package == "TREASURY":
        from scripts.treasury_core_release import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    elif package == "DOL_EDGE":
        from scripts.dol_edge_release import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    elif package == "SHARED_SCHEDULER":
        from scripts.shared_scheduler_release import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    elif package == "TREASURY_EDGE":
        from scripts.treasury_edge_release import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    elif package == "TREASURY_BRIDGE":
        from scripts.treasury_bridge_release import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    elif package == "TREASURY_ROUTE":
        from scripts.treasury_route_release import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    elif package == "SHARED_TICK_V3":
        from scripts.shared_tick_v3_release import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    elif package == "TREASURY_TICK_V5_ACTIVATION":
        from scripts.treasury_tick_v5_release import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    elif package == "DOL_GOLD":
        from scripts.dol_gold_release import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    elif package == "DOL":
        from scripts.dol_activation_release import validate_evidence

        validate_evidence(evidence, commit, candidate, datetime.now(timezone.utc))
    else:
        raise ValueError("Package validator not admitted")
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--candidate-sha256", required=True)
    parser.add_argument("--reviewed-record", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    record = json.loads(args.reviewed_record.read_text())
    raw = build(args.package, record, args.commit, args.candidate_sha256)
    descriptor = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as output:
        output.write(raw)


if __name__ == "__main__":
    main()
