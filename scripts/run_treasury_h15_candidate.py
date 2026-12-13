"""Rehearse the exact H.15 reconciliation profile against the existing Treasury fixture."""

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
