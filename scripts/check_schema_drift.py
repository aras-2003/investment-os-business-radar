"""Compare bounded private catalog manifests without exposing object identities."""

import argparse
import json
import re
from pathlib import Path

ARITY = {
    "schema": 1,
    "relation": 2,
    "column": 3,
    "index": 3,
    "constraint": 3,
    "policy": 3,
    "trigger": 3,
    "routine": 3,
    "sequence": 2,
}
DIGEST = re.compile(r"[0-9a-f]{64}")


def index_manifest(manifest):
    if (
        not isinstance(manifest, dict)
        or manifest.get("manifest_version") != 1
        or manifest.get("scope") != "postgres_catalog_v1"
        or type(manifest.get("server_version_num")) is not int
    ):
        raise ValueError("Invalid manifest header")
    schemas = manifest.get("schemas")
    rows = manifest.get("records")
    if (
        not isinstance(schemas, list)
        or not schemas
        or not all(isinstance(s, str) and s.strip() for s in schemas)
        or len(set(schemas)) != len(schemas)
        or not isinstance(rows, list)
        or not rows
    ):
        raise ValueError("Invalid scope or records")
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid record")
        kind = row.get("kind")
        identity = row.get("identity")
        hashes = (row.get("definition_sha256"), row.get("acl_sha256"))
        if (
            not isinstance(kind, str)
            or kind not in ARITY
            or not isinstance(identity, list)
            or len(identity) != ARITY[kind]
            or not all(isinstance(part, str) for part in identity)
            or not all(part.strip() for part in identity[:2])
            or identity[0] not in schemas
            or (kind != "routine" and not all(part.strip() for part in identity))
            or not all(isinstance(h, str) and DIGEST.fullmatch(h) for h in hashes)
        ):
            raise ValueError("Invalid record identity or digest")
        key = (kind, *identity)
        if key in result:
            raise ValueError("Duplicate record")
        result[key] = hashes
    if {key[1] for key in result if key[0] == "schema"} != set(schemas):
        raise ValueError("Missing selected schema")
    return result


def compare(expected, observed):
    left = index_manifest(expected)
    right = index_manifest(observed)
    common = left.keys() & right.keys()
    report = {
        "expected": len(left),
        "observed": len(right),
        "schema_scope_mismatch": int(set(expected["schemas"]) != set(observed["schemas"])),
        "server_version_mismatch": int(
            expected["server_version_num"] != observed["server_version_num"]
        ),
        "by_kind": {},
    }
    for kind in ARITY:
        report["by_kind"][kind] = {
            "missing": sum(k[0] == kind for k in left.keys() - right.keys()),
            "unexpected": sum(k[0] == kind for k in right.keys() - left.keys()),
            "definition_changed": sum(k[0] == kind and left[k][0] != right[k][0] for k in common),
            "acl_changed": sum(k[0] == kind and left[k][1] != right[k][1] for k in common),
        }
    return report


def is_clean(report):
    return not (
        report["schema_scope_mismatch"]
        or report["server_version_mismatch"]
        or any(count for group in report["by_kind"].values() for count in group.values())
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
        print("FAIL: invalid or incomplete private schema manifest")
        return 2
    print(json.dumps(report, sort_keys=True))
    return int(not is_clean(report))


if __name__ == "__main__":
    raise SystemExit(main())
