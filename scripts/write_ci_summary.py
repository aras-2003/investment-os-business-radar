"""Render a human-readable, fail-closed summary of public bootstrap jobs."""

import json
import os
import re
import subprocess
from pathlib import Path

GATES = [
    ("BOOTSTRAP", "Architecture policy", "Declared graph and policy"),
    ("QUALITY", "Quality matrix", "AR/DR coverage requirements and inventory guard"),
    ("SQL", "SQL static checks", "Synthetic SQL parse, format and complexity"),
    ("SECRETS", "Secret scanning", "Reachable Git history; not a data-loss guarantee"),
    ("WORKFLOW", "Workflow lint", "Actions syntax and expressions"),
    ("READABILITY", "Readability", "Canonical Python and text hygiene"),
    ("DATABASE", "PostgreSQL integration", "Isolated synthetic contract and rollback"),
]


def render(results):
    rows = [
        "# Business Radar — CI quality report",
        "",
        "**Scope: public engineering bootstrap and synthetic fixtures.**",
        "",
        "| Gate | Result | Verified scope |",
        "| --- | --- | --- |",
    ]
    failed = False
    for key, title, scope in GATES:
        result = results.get(key, "missing")
        status = "PASS" if result == "success" else "FAIL / UNVERIFIED"
        failed |= result != "success"
        rows.append(f"| {title} | {status} | {scope} |")
    rows.extend(
        [
            "",
            f"**Bootstrap decision: {'FAIL' if failed else 'PASS'}**",
            "",
            "**Production release: BLOCKED.** Source, actual metrics, real dependencies,",
            "PL/pgSQL, performance budgets and production parity are not reconciled.",
            "A green synthetic run does not certify the production system.",
            "",
        ]
    )
    return "\n".join(rows), failed


def evidence(results, checkout_sha):
    identities = {
        "candidate_sha": results.get("CANDIDATE_SHA", ""),
        "workflow_sha": results.get("GITHUB_SHA", ""),
        "checkout_sha": checkout_sha,
    }
    run = results.get("GITHUB_RUN_ID", "")
    attempt = results.get("GITHUB_RUN_ATTEMPT", "")
    event = results.get("GITHUB_EVENT_NAME", "")
    valid = (
        all(re.fullmatch(r"[0-9a-f]{40}", sha) for sha in identities.values())
        and identities["workflow_sha"] == checkout_sha
        and bool(re.fullmatch(r"[1-9][0-9]*", run))
        and bool(re.fullmatch(r"[1-9][0-9]*", attempt))
        and event in {"pull_request", "push", "workflow_dispatch", "schedule"}
        and (event == "pull_request" or identities["candidate_sha"] == checkout_sha)
    )
    gates = {}
    for key, _, _ in GATES:
        result = results.get(key, "missing")
        gates[key] = (
            result if result in {"success", "failure", "cancelled", "skipped"} else "missing"
        )
    passed = valid and all(result == "success" for result in gates.values())
    return {
        "schema_version": 2,
        "scope": "public_bootstrap_synthetic",
        "identity_valid": valid,
        "commits": identities if valid else {},
        "run_id": run if valid else None,
        "run_attempt": attempt if valid else None,
        "event": event if valid else None,
        "prerequisite_jobs": gates,
        "bootstrap_decision": "PASS" if passed else "FAIL",
        "production_release": "BLOCKED",
        "test_bundle_sha256": None,
    }


def main():
    report, failed = render(os.environ)
    destination = os.environ.get("QUALITY_REPORT_DIR")
    if destination:
        checkout_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        payload = evidence(os.environ, checkout_sha)
        failed |= payload["bootstrap_decision"] != "PASS"
        report += f"\n**Evidence identity: {'PASS' if payload['identity_valid'] else 'FAIL'}**\n"
        directory = Path(destination)
        directory.mkdir(parents=True, exist_ok=True)
        if not failed:
            # Import lazily to keep the report's pure functions usable in unit tests.
            from scripts.release_evidence import digest, make_bundle

            try:
                bundle = make_bundle(checkout_sha)
                (directory / "test-candidate.zip").write_bytes(bundle)
                payload["test_bundle_sha256"] = digest(bundle)
                report += f"\n**TEST bundle SHA-256: {digest(bundle)}**\n"
            except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
                failed = True
                payload["bootstrap_decision"] = "FAIL"
                report += "\n**TEST bundle generation: FAIL**\n"
        (directory / "quality-report.md").write_text(report, encoding="utf-8")
        (directory / "quality-report.json").write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    print(report)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as file:
            file.write(report)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
