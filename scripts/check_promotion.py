"""Check production candidate provenance; no deployment or credential access."""

import argparse
import re


def validate(event, ref, expected, actual, main_head):
    errors = []
    if event != "workflow_dispatch":
        errors.append("Production requires explicit workflow dispatch")
    if ref != "refs/heads/main":
        errors.append("Production candidate must originate from main")
    if not all(re.fullmatch(r"[0-9a-f]{40}", s or "") for s in (expected, actual, main_head)):
        errors.append("Missing or invalid commit identity")
    elif not expected == actual == main_head:
        errors.append("Candidate, checkout and current main must match")
    return errors


def main():
    parser = argparse.ArgumentParser()
    for name in ("event", "ref", "expected", "actual", "main-head"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    errors = validate(args.event, args.ref, args.expected, args.actual, args.main_head)
    for error in errors:
        print("BLOCKED:", error)
    if not errors:
        print("PASS: main candidate provenance only; deployment NOT authorized")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
