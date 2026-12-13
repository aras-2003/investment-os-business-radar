"""Rehearse the Treasury Gold and report-binding closure in disposable PostgreSQL."""

from scripts.check_control_runtime import PROFILES
from scripts.release_evidence import digest, read_commit_file

PROFILES_TO_TEST = (
    "bounded_treasury_gold_context_v1",
    "bounded_treasury_report_context_v1",
)


def rehearse(sql, commit):
    absent = (
        "SELECT to_regprocedure('investment_os_internal.br_gold_treasury_curve_context_v1"
        "(uuid,timestamptz)') IS NULL AND "
        "to_regprocedure('investment_os_internal.br_control_treasury_report_context_v1"
        "(timestamptz)') IS NULL;"
    )
    sql(absent, "t")
    sql("SELECT count(*) FROM public.market_observations;", "0")
    blocks = []
    tests = []
    for profile in PROFILES_TO_TEST:
        item = PROFILES[profile]
        artifact = read_commit_file(commit, item["source"])
        if digest(artifact) != item["sha256"]:
            raise ValueError("Treasury Gold artifact identity")
        blocks.append(artifact.decode())
        tests.append(read_commit_file(commit, item["test"]).decode())
    sql("BEGIN;\n" + "\n".join(blocks + tests) + "\nROLLBACK;\n")
    sql(absent, "t")
    sql("SELECT count(*) FROM public.market_observations;", "0")
    sql("SELECT count(*) FROM public.market_indicators;", "4")
    print("PASS: Treasury Gold context, UTC freshness, execution cutoff, ACL and rollback")
