"""Rehearse exact read-only Treasury Silver artifacts after synthetic smoke."""

import hashlib
import json

from scripts.check_control_runtime import PROFILES
from scripts.release_evidence import read_commit_file

PROFILES_IN_ORDER = (
    "bounded_treasury_silver_facts_v1",
    "bounded_treasury_silver_spreads_v1",
    "bounded_treasury_silver_binding_v1",
)
TEST = "tests/fixtures/treasury_silver_evidence_parity.sql"
COUNTS = (
    "SELECT (SELECT count(*) FROM investment_os_internal.br_control_execution_v1),"
    "(SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1),"
    "(SELECT count(*) FROM net.mock_queue);"
)


def rehearse(sql, commit):
    ledger = json.loads(read_commit_file(commit, "architecture/migrations.json"))
    sources = []
    for profile in PROFILES_IN_ORDER:
        expected = PROFILES[profile]
        entry = next(row for row in ledger["migrations"] if row["path"] == expected["source"])
        raw = read_commit_file(commit, entry["path"])
        if (
            hashlib.sha256(raw).hexdigest() != entry["sha256"]
            or entry["sha256"] != expected["sha256"]
        ):
            raise ValueError("Treasury Silver artifact identity")
        sources.append(raw.decode())
    before = sql(COUNTS)
    absent = (
        "SELECT to_regprocedure('investment_os_internal.br_silver_treasury_facts_v1"
        "(uuid,timestamptz)') IS NULL AND to_regprocedure("
        "'investment_os_internal.br_silver_treasury_spreads_v1(uuid,timestamptz)') IS NULL"
        " AND to_regprocedure("
        "'investment_os_internal.br_control_read_treasury_silver_v1(uuid,timestamptz)') IS NULL;"
    )
    fixture = read_commit_file(commit, TEST).decode()
    ddl = "\n".join(sources)
    sql("BEGIN;\n" + ddl + fixture + "ROLLBACK;\n")
    sql(absent, "t")
    sql(COUNTS, before)
    sql("BEGIN;\n" + ddl + "COMMIT;\n")
    sql("BEGIN READ ONLY;\n" + fixture + "ROLLBACK;\n")
    sql(COUNTS, before)
    print("PASS: Treasury Silver bound facts, spreads, cutoff, replay, ACL and rollback")
