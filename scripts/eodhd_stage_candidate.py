"""Build and validate a rollback-only private EODHD stage qualification bundle."""

import json
import re

from scripts.eodhd_stage_release import SHA, digest, prepare_rehearsal, read_commit_file
from scripts.eodhd_stage_scope import EXPRESSION, union_block

PACKAGE = "EODHD_STAGE"
SCOPE = "EODHD_DISABLED_SCHEMA_STAGE_CANDIDATE_V1"
STATUS = "CANDIDATE_NOT_DEPLOYABLE"
HEX = re.compile(r"[0-9a-f]{64}")
FILES = ("forward.sql", "rollback.sql", "verification.sql", "test-evidence.json")


def baseline_readback(baseline):
    """Read-only baseline verification; no database identity or private SQL literals."""
    if not HEX.fullmatch(baseline):
        raise ValueError("Invalid Bronze baseline fingerprint")
    return f"""BEGIN READ ONLY;
DO $p01_verify$
BEGIN
 IF encode(sha256(convert_to(({EXPRESSION}),'UTF8')),'hex')
    IS DISTINCT FROM '{baseline}' THEN
    RAISE EXCEPTION 'P01_STAGE_BASELINE_DRIFT';
 END IF;
END $p01_verify$;
ROLLBACK;
"""


def build_bundle(commit, baseline, read=read_commit_file):
    """All SQL ends in rollback; no production authorization or credentials."""
    if not SHA.fullmatch(commit) or not HEX.fullmatch(baseline):
        raise ValueError("Invalid candidate identity")
    plan = prepare_rehearsal(commit, read)
    prefix = "BEGIN;\nSET LOCAL lock_timeout='3s';\nSET LOCAL statement_timeout='30s';\n"
    if not plan.sql.startswith(prefix) or not plan.sql.endswith("ROLLBACK;\n"):
        raise ValueError("Unexpected stage transaction envelope")
    sql = prefix + union_block(commit, baseline, read) + plan.sql.removeprefix(prefix)
    verification = baseline_readback(baseline)
    evidence = {
        "status": STATUS,
        "public_source_commit": commit,
        "baseline_predicate_sha256": baseline,
        "stage_sql_sha256": plan.sql_sha256,
        "activation_allowed": False,
        "corrective_qualified": False,
        "limitations": [
            "Rollback-only combined candidate; no committed deployment or hosted execution.",
            "rollback.sql verifies baseline after transaction rollback, not post-commit correction.",
        ],
    }
    files = {
        "forward.sql": sql.encode(),
        "rollback.sql": verification.encode(),
        "verification.sql": verification.encode(),
        "test-evidence.json": (json.dumps(evidence, sort_keys=True, indent=2) + "\n").encode(),
    }
    manifest = {
        "schema_version": 1,
        "package": PACKAGE,
        "scope": SCOPE,
        "files": {name: digest(raw) for name, raw in files.items()},
    }
    files["manifest.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    return files


def verify_bundle(commit, files, read=read_commit_file):
    """Reject arbitrary private SQL even when its manifest hashes are internally consistent."""
    evidence = json.loads(files["test-evidence.json"])
    source_commit = evidence["public_source_commit"]
    baseline = evidence["baseline_predicate_sha256"]
    expected = build_bundle(source_commit, baseline, read)
    if files != expected:
        raise ValueError("EODHD private candidate differs from pinned rollback-only builder")
    # Exact current main must still produce the same stage and additive scope body.
    current = build_bundle(commit, baseline, read)
    if any(current[name] != expected[name] for name in FILES[:3]):
        raise ValueError("EODHD current-main replay identity drift")
    return digest(files["manifest.json"])
