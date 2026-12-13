"""Rollback-only Warsaw occurrence and dispatch regression against the shared ledger."""

from scripts.release_evidence import digest, read_commit_file

ARTIFACTS = (
    (
        "tests/fixtures/treasury_warsaw_slot_dependency.sql",
        "6a184cf957189c5f3b0af3f83e972c90955b1e6d5481b7eec21bc70293e7d2c5",
    ),
    (
        "business-radar/control-plane/orchestration/plan_treasury_slot_v1.sql",
        "ee31f54df69a09c17e2640c1ca05b75886a21d678c2e910343b8c2c44ba31bbc",
    ),
    (
        "business-radar/control-plane/orchestration/dispatch_execution_v2.sql",
        "a2486b66e7366ff526e6d8d0a49f85285a828370636719d7249864411bae448a",
    ),
)
TEST = "tests/fixtures/treasury_warsaw_cadence.sql"


def rehearse(sql, commit):
    sources = []
    for path, expected in ARTIFACTS:
        raw = read_commit_file(commit, path)
        if digest(raw) != expected:
            raise ValueError("Treasury Warsaw artifact drift")
        sources.append(raw.decode())
    ledger = (
        "SELECT encode(sha256(convert_to(coalesce(jsonb_agg(to_jsonb(e) "
        "ORDER BY execution_id)::text,'[]'),'UTF8')),'hex') "
        "FROM investment_os_internal.br_control_execution_v1 e;"
    )
    before = sql(ledger)
    sql("BEGIN;\n" + "\n".join(sources) + read_commit_file(commit, TEST).decode() + "ROLLBACK;\n")
    sql(ledger, before)
    sql("SELECT count(*) FROM net.mock_queue;", "1")
    sql("SELECT active FROM cron.job WHERE jobname='business-radar-control-plane';", "t")
    print("PASS: Warsaw boundaries, legacy smoke, daily cap, exact dispatcher and rollback")
