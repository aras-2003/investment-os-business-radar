"""Rehearse the exact H.15 reconciliation profile against the existing Treasury fixture."""

from scripts import treasury_h15_release as h15
from scripts import treasury_silver_release as silver
from scripts.check_control_runtime import PROFILES
from scripts.release_evidence import digest, read_commit_file

PROFILE = "bounded_treasury_h15_reconcile_v1"


def rehearse(sql, commit):
    item = PROFILES[PROFILE]
    ddl = read_commit_file(commit, item["source"])
    fixture = read_commit_file(commit, item["dependency_fixture"])
    test = read_commit_file(commit, item["test"])
    if digest(ddl) != item["sha256"] or digest(fixture) != item["dependency_fixture_sha256"]:
        raise ValueError("Treasury H15 artifact identity")
    absent = (
        "SELECT to_regprocedure('investment_os_internal.br_silver_treasury_h15_reconcile_v1"
        "(uuid,timestamptz)') IS NULL AND to_regclass('public.market_indicators') IS NULL"
        " AND to_regclass('public.market_observations') IS NULL;"
    )
    sql(absent, "t")
    sql("BEGIN;\n" + fixture.decode() + ddl.decode() + test.decode() + "ROLLBACK;\n")
    sql(absent, "t")
    print("PASS: Treasury H15 classification, vintage cutoff, replay, ACL and rollback")
    rehearse_release(sql, commit, fixture)


def rehearse_release(sql, commit, fixture):
    sql(fixture.decode())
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
    # The independent fixture has four configured series and no H15 observations.
    values["summary_hash"] = sql(
        "SELECT encode(sha256(convert_to(jsonb_build_object("
        "'total',4,'exact',0,'missing',4,'conflict',0,'mismatch',0,"
        "'contract_mismatch',0,'max_absolute_delta_bp',NULL)::text,'UTF8')),'hex');"
    )
    args = tuple(item for key, value in values.items() for item in ("-v", f"{key}={value}"))
    forward = h15.make_forward(commit)
    bad = tuple("summary_hash=" + "0" * 64 if x.startswith("summary_hash=") else x for x in args)
    sql(forward, extra=bad, failure="TREASURY_H15_RELEASE_PARITY")
    sql(h15.ABSENT, "t")
    sql(forward.removesuffix("COMMIT;\n") + "ROLLBACK;\n", extra=args)
    sql(h15.ABSENT, "t")
    sql(forward, extra=args)
    sql(h15.make_readback(commit), extra=args)
    sql(forward, extra=args, failure="TREASURY_H15_EXISTS_OR_LOCKED")
    sql("SELECT count(*) FROM public.market_observations;", "0")
    sql("SELECT count(*) FROM public.market_indicators;", "4")
    print(f"TREASURY_H15 candidate_sha256={h15.candidate_digest(commit)} commit={commit}")
