"""Source-local protected release rehearsal; P07 must attach to existing CI runner."""

import json

from scripts import treasury_gold_release as gold
from scripts import treasury_h15_release as h15
from scripts import treasury_silver_release as silver
from scripts.release_evidence import digest, read_commit_file


def rehearse(sql, commit):
    queries = {
        "bronze_catalog": silver.CATALOG,
        "execution_catalog": silver.EXECUTION_CATALOG,
        "parser_hash": silver.PARSER_HASH,
        "indicators_catalog": h15.INDICATORS_CATALOG,
        "observations_catalog": h15.OBSERVATIONS_CATALOG,
    }
    values = {
        key: sql("SET search_path=pg_catalog;\n" + query + ";") for key, query in queries.items()
    }
    values["capture_hash"] = sql(
        "SELECT body_sha256 FROM investment_os_internal.br_bronze_capture_v1 "
        "WHERE source_profile='US_TREASURY_STATIC';"
    )
    values["execution_id"] = sql(
        "SELECT execution_id FROM investment_os_internal.br_control_execution_v1 "
        "WHERE process_id='B.TREASURY.CAPTURE.001' AND state='SUCCEEDED';"
    )
    values["summary_hash"] = sql(
        "SELECT encode(sha256(convert_to(jsonb_build_object("
        "'total',4,'exact',0,'missing',4,'conflict',0,'mismatch',0,"
        "'contract_mismatch',0,'max_absolute_delta_bp',NULL)::text,'UTF8')),'hex');"
    )
    args = tuple(item for key, value in values.items() for item in ("-v", f"{key}={value}"))
    forward = gold.make_forward(commit)
    bad = tuple("summary_hash=" + "0" * 64 if x.startswith("summary_hash=") else x for x in args)
    sql(gold.ABSENT, "t")
    sql(forward, extra=bad, failure="TREASURY_H15_RELEASE_PARITY")
    sql(gold.ABSENT, "t")
    sql(forward.removesuffix("COMMIT;\n") + "ROLLBACK;\n", extra=args)
    sql(gold.ABSENT, "t")
    sql(forward, extra=args)
    sql(gold.make_readback(commit), extra=args)
    sql(forward, extra=args, failure="TREASURY_GOLD_EXISTS_OR_LOCKED")
    sql("SELECT count(*) FROM public.market_observations;", "0")
    sql("SELECT count(*) FROM public.market_indicators;", "4")
    print(f"TREASURY_GOLD candidate_sha256={gold.candidate_digest(commit)} commit={commit}")
    rehearse_event_binding(sql, commit)


def rehearse_event_binding(sql, commit):
    # Run before inactive finalizer release rehearsal; both G2 objects absent.
    ledger = json.loads(read_commit_file(commit, "architecture/migrations.json"))
    blocks = []
    for identity in ("BR-C-RETRIEVAL-01", "BR-C-SHARED-13"):
        row = next(item for item in ledger["migrations"] if item["id"] == identity)
        raw = read_commit_file(commit, row["path"])
        if digest(raw) != row["sha256"]:
            raise ValueError("Treasury event-to-Gold artifact identity")
        blocks.append(raw.decode())
    counts = (
        "SELECT (SELECT count(*) FROM investment_os_internal.br_control_execution_v1),"
        "(SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1),"
        "(SELECT count(*) FROM net._http_response),(SELECT count(*) FROM net.mock_queue);"
    )
    absent = (
        "SELECT to_regclass('investment_os_internal.br_bronze_retrieval_event_v1') IS NULL "
        "AND to_regprocedure('investment_os_internal.br_control_finalize_execution_v3(uuid)') IS NULL;"
    )
    before = sql(counts)
    sql(absent, "t")
    fixture = read_commit_file(
        commit, "tests/fixtures/treasury_gold_event_binding_parity.sql"
    ).decode()
    sql("BEGIN;\n" + "\n".join(blocks) + fixture + "ROLLBACK;\n")
    sql(absent, "t")
    sql(counts, before)
    print("PASS: Treasury event-to-Gold report cutoff and rollback")
