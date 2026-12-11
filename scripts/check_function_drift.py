"""Compare private function manifests; log aggregate counts only."""

import argparse
import json
import re
from pathlib import Path

SHA256 = re.compile(r"[0-9a-f]{64}")
FIELDS = ("schema_name", "function_name", "identity_args", "language", "definition_sha256")


def index_manifest(manifest):
    if not isinstance(manifest, dict) or manifest.get("manifest_version") != 1:
        raise ValueError("Invalid manifest version")
    schemas = manifest.get("schemas")
    rows = manifest.get("functions")
    version = manifest.get("server_version_num")
    if (
        not isinstance(schemas, list)
        or not schemas
        or not all(isinstance(s, str) and s.strip() for s in schemas)
        or len(set(schemas)) != len(schemas)
        or not isinstance(version, int)
        or not isinstance(rows, list)
        or not rows
    ):
        raise ValueError("Invalid or empty manifest")
    index = {}
    for row in rows:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in FIELDS):
            raise ValueError("Invalid function record")
        schema, name, args, language, digest = (row[k] for k in FIELDS)
        key = (schema, name, args)
        if (
            schema not in schemas
            or not name.strip()
            or language not in {"sql", "plpgsql"}
            or not SHA256.fullmatch(digest)
            or key in index
        ):
            raise ValueError("Invalid or duplicate function record")
        index[key] = (language, digest)
    return index


def compare(expected, observed):
    left = index_manifest(expected)
    right = index_manifest(observed)
    common = left.keys() & right.keys()
    return {
        "expected": len(left),
        "observed": len(right),
        "matched": sum(left[k] == right[k] for k in common),
        "changed": sum(left[k] != right[k] for k in common),
        "missing": len(left.keys() - right.keys()),
        "unexpected": len(right.keys() - left.keys()),
        "schema_scope_mismatch": int(set(expected["schemas"]) != set(observed["schemas"])),
        "server_version_mismatch": int(
            expected["server_version_num"] != observed["server_version_num"]
        ),
    }


def is_clean(report):
    return not any(
        report[k]
        for k in (
            "changed",
            "missing",
            "unexpected",
            "schema_scope_mismatch",
            "server_version_mismatch",
        )
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--expected", required=True, type=Path)
    parser.add_argument("--observed", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = compare(
            json.loads(args.expected.read_text()),
            json.loads(args.observed.read_text()),
        )
    except (OSError, ValueError, TypeError):
        print("FAIL: invalid, missing, empty or duplicate manifest records")
        return 1
    print(json.dumps(report, sort_keys=True))
    print("UNVERIFIED: tables, ACL, RLS, triggers, Edge, cron and runtime data")
    return int(not is_clean(report))


if __name__ == "__main__":
    raise SystemExit(main())
