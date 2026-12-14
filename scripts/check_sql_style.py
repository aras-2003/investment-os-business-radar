"""Check canonical SQL-language function bodies without rewriting tracked source."""

import json
import logging
import subprocess
import warnings
from pathlib import Path
from textwrap import dedent

from pglast import prettify
from pglast.parser import parse_sql_json

from scripts.check_bronze_schema import schema_paths
from scripts.check_p03_sec_rehearsal import FIXTURES as SEC_REHEARSAL_FIXTURES
from scripts.check_sql import ADAPTER_FIXTURES, CATALOG_EXPORTS, strings, walk
from scripts.check_treasury_control_candidate import FIXTURES as TREASURY_CONTROL_FIXTURES
from scripts.check_worker_claim_bridge import PATH as BRIDGE_PATH
from scripts.process_profiles import dependency_fixtures, procedural_paths

ROOT = Path(__file__).resolve().parents[1]


def normalize_body(body):
    return dedent(body).strip().removesuffix(";").rstrip()


def canonical_body(body):
    # The formatter's safety belt compares ASTs. Do not log SQL on a formatter defect.
    logger = logging.getLogger("pglast")
    previous = logger.disabled
    logger.disabled = True
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            formatted = prettify(
                body, safety_belt=True, preserve_comments=True, compact_lists_margin=100
            )
    finally:
        logger.disabled = previous
    return normalize_body(formatted)


def check_bodies(sql):
    errors = []
    for key, node in walk(json.loads(parse_sql_json(sql))):
        if key != "CreateFunctionStmt":
            continue
        options = {
            item["DefElem"]["defname"]: item["DefElem"].get("arg", {})
            for item in node.get("options", [])
            if "DefElem" in item
        }
        language = options.get("language", {}).get("String", {}).get("sval")
        body = strings(options.get("as", {}).get("List", {}).get("items", []))
        if language != "sql" or len(body) != 1:
            errors.append("Unsupported function formatting contract")
            continue
        if normalize_body(body[0]) != canonical_body(body[0]):
            errors.append("Noncanonical SQL-language body")
    return errors


def main():
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    errors = []
    try:
        ledger = json.loads((ROOT / "architecture/migrations.json").read_text())
        procedural = procedural_paths(ledger) | schema_paths(ledger)
        fixtures = dependency_fixtures(ledger)
        for name in tracked:
            if (
                name in procedural
                or name in fixtures
                or name in TREASURY_CONTROL_FIXTURES
                or name in SEC_REHEARSAL_FIXTURES
                or name == BRIDGE_PATH
            ):
                continue  # Dedicated procedural formatter gate in check_sql.
            if name.lower().endswith(".sql") and name not in (CATALOG_EXPORTS | ADAPTER_FIXTURES):
                errors.extend(check_bodies((ROOT / name).read_text()))
    except Exception:
        errors.append("SQL formatting verification failed (redacted)")
    for error in sorted(set(errors)):
        print(f"FAIL: {error}")
    if not errors:
        print("PASS: canonical SQL-language function body formatting")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
