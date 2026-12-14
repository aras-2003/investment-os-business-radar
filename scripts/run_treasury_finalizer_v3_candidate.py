"""Rehearse inactive v3 release on the disposable Treasury core database only."""

import json

from scripts import treasury_finalizer_v3_release as v3
from scripts import treasury_silver_release as silver
from scripts import treasury_tick_v3_release_candidate as tick
from scripts.release_evidence import digest, read_commit_file

SCHEMA_V3 = "business-radar/control-plane/audit/execution_schema_v3.sql"
LEDGER = (
    "SELECT encode(sha256(convert_to(coalesce(jsonb_agg(to_jsonb(e) "
    "ORDER BY execution_id)::text,'[]'),'UTF8')),'hex') "
    "FROM investment_os_internal.br_control_execution_v1 e;"
)
COUNTS = (
    "SELECT (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1),"
    "(SELECT count(*) FROM net.mock_queue),(SELECT count(*) FROM net._http_response),"
    "(SELECT count(*) FROM cron.job WHERE active);"
)


def rehearse(sql, commit):
    # Existing Treasury core runner ends with execution schema v2 and tick v3.
    # Extend disposable schema only; no ETFIQ v4 or mock tick dispatch.
    ledger = json.loads(read_commit_file(commit, "architecture/migrations.json"))
    row = next(item for item in ledger["migrations"] if item["path"] == SCHEMA_V3)
    raw = read_commit_file(commit, SCHEMA_V3)
    if digest(raw) != row["sha256"]:
        raise ValueError("Treasury finalizer rehearsal schema identity")
    sql(raw.decode())
    sql(v3.pinned(commit, "bounded_control_tick_v4", read_commit_file))
    before = sql(LEDGER)
    counts = sql(COUNTS)
    event, _ = v3.sources(commit)
    sql(v3.ABSENT, "t")
    event_catalog = sql(
        "BEGIN;\nSET LOCAL search_path=pg_catalog;\n" + event + v3.EVENT_CATALOG + ";\nROLLBACK;\n"
    )
    sql(v3.ABSENT, "t")
    values = {
        "bronze_catalog": sql("SET search_path=pg_catalog;\n" + silver.CATALOG + ";"),
        "execution_catalog": sql("SET search_path=pg_catalog;\n" + silver.EXECUTION_CATALOG + ";"),
        "parser_hash": sql("SET search_path=pg_catalog;\n" + silver.PARSER_HASH + ";"),
        "capture_hash": sql(
            "SELECT body_sha256 FROM investment_os_internal.br_bronze_capture_v1 "
            "WHERE source_profile='US_TREASURY_STATIC';"
        ),
        "execution_id": sql(
            "SELECT execution_id FROM investment_os_internal.br_control_execution_v1 "
            "WHERE process_id='B.TREASURY.CAPTURE.001' AND state='SUCCEEDED';"
        ),
        "event_catalog": event_catalog,
    }
    args = tuple(item for key, value in values.items() for item in ("-v", f"{key}={value}"))
    bad = tuple("event_catalog=" + "0" * 64 if x.startswith("event_catalog=") else x for x in args)
    forward = v3.make_forward(commit)
    sql(forward, extra=bad, failure="TREASURY_FINALIZER_V3_EVENT_CATALOG")
    sql(v3.ABSENT, "t")
    sql(forward.removesuffix("COMMIT;\n") + "ROLLBACK;\n", extra=args)
    sql(v3.ABSENT, "t")
    sql(LEDGER, before)
    sql(COUNTS, counts)
    sql(forward, extra=args)
    sql(v3.make_readback(commit), extra=args)
    sql(forward, extra=args, failure="TREASURY_FINALIZER_V3_EXISTS_OR_BUSY")
    sql(LEDGER, before)
    sql(COUNTS, counts)
    print(f"TREASURY_FINALIZER_V3 candidate_sha256={v3.candidate_digest(commit)} commit={commit}")

    # A disposable queue double only. No provider requests or scheduler changes.
    sql("CREATE TABLE net.http_request_queue(id bigint);")
    activate = tick.make_forward(commit)
    sql("INSERT INTO net.http_request_queue VALUES (1);")
    sql(activate, extra=args, failure="TREASURY_TICK_NOT_DRAINED")
    sql("DELETE FROM net.http_request_queue;")
    sql(activate, extra=bad, failure="TREASURY_TICK_EVENT_DRIFT")
    sql(activate.removesuffix("COMMIT;\n") + "ROLLBACK;\n", extra=args)
    sql(v3.make_readback(commit), extra=args)
    sql(LEDGER, before)
    sql(COUNTS, counts)
    sql(activate, extra=args)
    sql(tick.make_readback(commit), extra=args)
    sql(activate, extra=args, failure="TREASURY_WARSAW_FUNCTION")
    sql(LEDGER, before)
    sql(COUNTS, counts)
    sql("SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1;", "0")
    # Synthetic preservation sentinel, not a real retrieval or historical backfill.
    sql("""
INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1 (
    execution_id,control_request_id,capture_id,response_sha256,response_hash_basis,retrieved_at
)
SELECT e.execution_id,e.request_id,c.capture_id,c.body_sha256,'ORIGINAL_HTTP_BYTES',c.recorded_at
FROM investment_os_internal.br_control_execution_v1 e
JOIN investment_os_internal.br_bronze_capture_v1 c ON c.capture_id=e.result_ref
WHERE e.process_id='B.TREASURY.CAPTURE.001' AND e.state='SUCCEEDED';
""")
    events = LEDGER.replace("br_control_execution_v1", "br_bronze_retrieval_event_v1")
    event_before = sql(events)
    sql("SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1;", "1")
    reverse = tick.make_reverse(commit)
    sql("INSERT INTO net.http_request_queue VALUES (1);")
    sql(reverse, extra=args, failure="TREASURY_TICK_NOT_DRAINED")
    sql("DELETE FROM net.http_request_queue;")
    sql(reverse, extra=args)
    sql(tick.make_readback(commit, active=False), extra=args)
    sql(reverse, extra=args, failure="TREASURY_WARSAW_FUNCTION")
    sql(activate, extra=args, failure="TREASURY_FINALIZER_V3_EVENT_CATALOG")
    sql(events, event_before)
    sql(LEDGER, before)
    sql(COUNTS, counts)
    sql("SELECT count(*) FROM net.http_request_queue;", "0")
    print("PASS: Treasury draft committed reversal preserves synthetic event and existing state")
    print(
        f"TREASURY_TICK_V3 draft_candidate_sha256={tick.candidate_digest(commit)} commit={commit}"
    )
