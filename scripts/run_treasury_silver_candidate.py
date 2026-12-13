"""Rehearse exact read-only Treasury Silver artifacts after synthetic smoke."""

import hashlib
import json

from scripts.check_control_runtime import PROFILES
from scripts.release_evidence import read_commit_file
from scripts.treasury_silver_release import (
    ABSENT,
    CATALOG,
    EXECUTION_CATALOG,
    PARSER_HASH,
    candidate_digest,
    make_forward,
    make_readback,
)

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
    rehearse_release(sql, commit)
    sql("BEGIN READ ONLY;\n" + fixture + "ROLLBACK;\n")
    sql(COUNTS, before)
    print("PASS: Treasury Silver bound facts, spreads, cutoff, replay, ACL and rollback")


def rehearse_release(sql, commit):
    values = {
        "bronze_catalog": sql("SET search_path=pg_catalog;\n" + CATALOG + ";"),
        "execution_catalog": sql("SET search_path=pg_catalog;\n" + EXECUTION_CATALOG + ";"),
        "parser_hash": sql("SET search_path=pg_catalog;\n" + PARSER_HASH + ";"),
        "capture_hash": sql(
            "SELECT body_sha256 FROM investment_os_internal.br_bronze_capture_v1 "
            "WHERE source_profile='US_TREASURY_STATIC';"
        ),
        "execution_id": sql(
            "SELECT execution_id FROM investment_os_internal.br_control_execution_v1 "
            "WHERE process_id='B.TREASURY.CAPTURE.001' AND state='SUCCEEDED';"
        ),
    }
    args = tuple(item for key, value in values.items() for item in ("-v", f"{key}={value}"))
    wrong = tuple("capture_hash=" + "0" * 64 if x.startswith("capture_hash=") else x for x in args)
    forward = make_forward(commit)
    before = sql(COUNTS)
    sql(forward, extra=wrong, failure="TREASURY_SILVER_BASELINE")
    sql(ABSENT, "t")
    sql(forward.removesuffix("COMMIT;\n") + "ROLLBACK;\n", extra=args)
    sql(ABSENT, "t")
    sql(COUNTS, before)
    sql(forward, extra=args)
    sql(make_readback(commit), extra=args)
    sql(forward, extra=args, failure="TREASURY_SILVER_EXISTS_OR_LOCKED")
    sql(COUNTS, before)
    print(f"TREASURY_SILVER candidate_sha256={candidate_digest(commit)} commit={commit}")
