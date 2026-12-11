"""Render a human-readable, fail-closed summary of public bootstrap jobs."""

import os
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


def main():
    report, failed = render(os.environ)
    print(report)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as file:
            file.write(report)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
