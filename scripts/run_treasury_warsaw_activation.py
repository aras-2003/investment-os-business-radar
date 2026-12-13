"""Run the exact protected activation transaction against the completed mock smoke."""

from scripts.release_evidence import read_commit_file
from scripts.run_treasury_warsaw_candidate import ARTIFACTS
from scripts.shared_scheduler_release import CORE_CATALOG
from scripts.treasury_warsaw_release import (
    HELPER_HASH,
    OTHER_CORE,
    PLANNER,
    candidate_digest,
    make_forward,
    make_readback,
)

LEDGER = (
    "SELECT encode(sha256(convert_to(coalesce(jsonb_agg(to_jsonb(e) "
    "ORDER BY execution_id)::text,'[]'),'UTF8')),'hex') "
    "FROM investment_os_internal.br_control_execution_v1 e;"
)


def rehearse(sql, commit, expected, route_extra):
    sql(read_commit_file(commit, ARTIFACTS[0][0]).decode())
    values = {
        "expected_core": sql("SET search_path=pg_catalog;\n" + CORE_CATALOG + ";"),
        "expected_unchanged_core": sql("SET search_path=pg_catalog;\n" + OTHER_CORE + ";"),
        "expected_helper": sql("SET search_path=pg_catalog;\n" + HELPER_HASH + ";"),
        "expected_smoke_capture": sql(
            "SELECT body_sha256 FROM investment_os_internal.br_bronze_capture_v1 "
            "WHERE source_profile='US_TREASURY_STATIC';"
        ),
        "smoke_execution_id": sql(
            "SELECT execution_id FROM investment_os_internal.br_control_execution_v1 "
            "WHERE process_id='B.TREASURY.CAPTURE.001';"
        ),
    }
    # route_extra is alternating -v and value; reconstruct without a dangling flag.
    extra = tuple(
        item
        for flag, value in zip(route_extra[::2], route_extra[1::2])
        if not value.startswith("expected_core=")
        for item in (flag, value)
    )
    extra += tuple(item for k, v in values.items() for item in ("-v", f"{k}={v}"))
    before = sql(LEDGER)
    forward = make_forward(commit)
    wrong = tuple(
        "expected_smoke_capture=" + "0" * 64 if v.startswith("expected_smoke_capture=") else v
        for v in extra
    )
    sql(forward, fingerprint=expected, extra=wrong, failure="TREASURY_WARSAW_IDENTITY")
    sql(LEDGER, before)
    sql(forward.removesuffix("COMMIT;\n") + "ROLLBACK;\n", fingerprint=expected, extra=extra)
    sql(f"SELECT to_regprocedure('{PLANNER}') IS NULL;", "t")
    sql(LEDGER, before)
    sql(forward, fingerprint=expected, extra=extra)
    sql(make_readback(commit), fingerprint=expected, extra=extra)
    sql(LEDGER, before)
    sql("SELECT count(*) FROM net.mock_queue;", "1")
    sql("SELECT active FROM cron.job WHERE jobname='business-radar-control-plane';", "t")
    sql(forward, fingerprint=expected, extra=extra, failure="TREASURY_ROUTE_READBACK_REJECTED")
    sql(LEDGER, before)
    print("PASS: exact Warsaw activation, smoke preserved, rollback and no dispatch")
    print(f"TREASURY_WARSAW_ACTIVATION candidate_sha256={candidate_digest(commit)} commit={commit}")
