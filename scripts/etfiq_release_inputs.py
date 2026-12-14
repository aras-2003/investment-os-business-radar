"""Read-only ETFIQ release input inventory; never build or execute deployment SQL."""

import argparse
import hashlib
import json
import subprocess

from scripts.release_evidence import SHA, digest, read_commit_file, valid_bundle_scope

SPEC = "architecture/ETFIQ-RELEASE-INPUTS.json"
LEDGER = "architecture/migrations.json"


def git_blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def inspect(spec, ledger, read, qualified=valid_bundle_scope):
    """Match the exact rehearsed artifacts to an admitted ledger closure."""
    if spec["schema_version"] != 1 or spec["scope"] != "ETFIQ_TEST_INPUT_CLOSURE_ONLY":
        raise ValueError("ETFIQ_INPUT_SPEC")
    entries = ledger["migrations"]
    index = {entry["id"]: entry for entry in entries}
    if len(index) != len(entries):
        raise ValueError("ETFIQ_DUPLICATE_MIGRATION")
    selected = {}
    blockers = []
    pending = []

    def admit(entry, expected, label, match_blob=False):
        if (
            entry["status"] != "TEST_ONLY"
            or entry["contract"]["source"] != entry["path"]
            or entry["contract"]["id"] != entry["process_id"]
            or not qualified(entry)
        ):
            blockers.append(f"{label}:UNQUALIFIED")
            return
        raw = read(entry["path"])
        actual = git_blob(raw) if match_blob else digest(raw)
        if digest(raw) != entry["sha256"] or actual != expected:
            blockers.append(f"{label}:ARTIFACT_DRIFT")
            return
        if entry["id"] in selected:
            blockers.append(f"{label}:DUPLICATE_INPUT")
            return
        selected[entry["id"]] = {
            "id": entry["id"],
            "path": entry["path"],
            "sha256": entry["sha256"],
        }

    for pin in spec["canonical"]:
        entry = index.get(pin["id"])
        if entry is None:
            blockers.append(f"{pin['id']}:MISSING_CANONICAL")
        elif any(entry[key] != pin[key] for key in ("path", "process_id", "sha256")):
            blockers.append(f"{pin['id']}:LEDGER_DRIFT")
        else:
            admit(entry, pin["sha256"], pin["id"])

    for pin in spec["pending"]:
        matches = [
            entry
            for entry in entries
            if entry["contract"].get("implementation") == pin["implementation"]
        ]
        if not matches:
            pending.append(pin["name"])
        elif len(matches) != 1:
            blockers.append(f"{pin['name']}:AMBIGUOUS_ADMISSION")
        elif not matches[0]["process_id"].startswith(
            ("C.ETFIQ.", "B.ETFIQ.") if pin["name"] == "capture" else "C.ETFIQ."
        ):
            blockers.append(f"{pin['name']}:PROCESS_SCOPE")
        else:
            admit(matches[0], pin["git_blob"], pin["name"], match_blob=True)

    # Ledger order is the dependency order, not an instruction to apply these migrations.
    seen = set()
    for entry in entries:
        if entry["id"] not in selected:
            continue
        if not set(entry["depends_on"]) <= seen:
            blockers.append(f"{entry['id']}:DEPENDENCY_NOT_IN_ORDERED_CLOSURE")
        seen.add(entry["id"])

    return {
        "scope": spec["scope"],
        "rehearsed_main": spec["rehearsed_main"],
        "status": "BLOCKED" if pending or blockers else "TEST_INPUT_CLOSURE_COMPLETE",
        "expected": len(spec["canonical"]) + len(spec["pending"]),
        "matched": len(selected),
        "pending_admission": pending,
        "blockers": blockers,
        "ordered_inputs": [selected[entry["id"]] for entry in entries if entry["id"] in selected],
        "activation_only": [
            pin["name"] for pin in spec["pending"] if pin["phase"] == "activation_only"
        ],
        "production_authorized": False,
    }


def audit(commit, read_file=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("ETFIQ_EXACT_COMMIT_REQUIRED")
    spec = json.loads(read_file(commit, SPEC))
    ledger = json.loads(read_file(commit, LEDGER))
    return inspect(spec, ledger, lambda path: read_file(commit, path)) | {"commit": commit}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    try:
        result = audit(args.commit)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        print(json.dumps({"status": "BLOCKED", "reason": "INVALID_OR_UNAVAILABLE_INPUT"}))
        return 1
    print(json.dumps(result, indent=2))
    return int(result["status"] == "BLOCKED")


if __name__ == "__main__":
    raise SystemExit(main())
