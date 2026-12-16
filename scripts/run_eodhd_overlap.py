"""Require observed PostgreSQL lock contention on exact EODHD application SQL."""

import subprocess
import time
from concurrent.futures import ThreadPoolExecutor


def query(cmd, sql):
    result = subprocess.run(
        cmd + ["-qAt", "-c", sql], capture_output=True, check=True, timeout=20
    )
    return result.stdout.decode().strip()


def await_true(cmd, sql):
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        if query(cmd, sql) == "t":
            return
        time.sleep(0.1)
    raise ValueError("EODHD expected actual lock observation missing")


def invocation(layer, case):
    function = {
        "bronze": "br_eodhd_finalize_receipt_v1(execution_id)",
        "silver": "br_silver_eodhd_publish_event_v1(execution_id,selected)",
    }[layer]
    return (
        f"SELECT investment_os_internal.{function}->>'status' "
        f"FROM investment_os_internal.p01_case_input WHERE case_no={case};"
    )


def race(cmd, layer, first, second, disposition, expected):
    first_sql = (
        "BEGIN; SET LOCAL application_name='p01_overlap_a'; "
        "SET LOCAL statement_timeout='15s'; "
        + invocation(layer, first)
        + " SELECT pg_sleep(6); "
        + disposition
        + ";"
    )
    second_sql = (
        "BEGIN; SET LOCAL application_name='p01_overlap_b'; "
        "SET LOCAL statement_timeout='15s'; "
        + invocation(layer, second)
        + " COMMIT;"
    )
    sleeping = """
SELECT EXISTS(SELECT 1 FROM pg_stat_activity
 WHERE datname=current_database() AND application_name='p01_overlap_a'
 AND wait_event='PgSleep')
"""
    blocked = """
SELECT EXISTS(SELECT 1 FROM pg_stat_activity b JOIN pg_stat_activity a
 ON a.pid=ANY(pg_blocking_pids(b.pid))
 WHERE a.datname=current_database() AND b.datname=current_database()
 AND a.application_name='p01_overlap_a' AND b.application_name='p01_overlap_b'
 AND b.wait_event_type='Lock')
"""
    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(query, cmd, first_sql)
        await_true(cmd, sleeping)
        b = pool.submit(query, cmd, second_sql)
        await_true(cmd, blocked)
        observed = (a.result(), b.result())
    if observed != expected:
        raise ValueError(f"EODHD overlap outcome mismatch: {layer} {disposition} {observed}")
    print(f"PASS: EODHD {layer} {disposition} actual lock wait; {observed}")


def run_overlap(cmd):
    race(cmd, "bronze", 1, 2, "COMMIT", ("SUCCEEDED", "SUCCEEDED"))
    race(cmd, "bronze", 3, 3, "COMMIT", ("SUCCEEDED", "ALREADY_RECORDED"))
    race(cmd, "bronze", 4, 4, "ROLLBACK", ("SUCCEEDED", "SUCCEEDED"))
    race(cmd, "silver", 1, 1, "COMMIT", ("VERIFIED_WRITTEN", "ALREADY_RECORDED"))
    race(cmd, "silver", 2, 2, "ROLLBACK", ("VERIFIED_NO_CHANGE", "VERIFIED_NO_CHANGE"))
    for case in (3, 4):
        if query(cmd, invocation("silver", case)) != "VERIFIED_NO_CHANGE":
            raise ValueError("EODHD remaining event did not preserve original revision")
    assertion = """
SELECT
    (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)=1
    AND (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)=4
    AND (SELECT count(*) FROM investment_os_internal.br_control_execution_v1 WHERE state='SUCCEEDED')=4
    AND (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1)=4
    AND (SELECT count(*) FROM investment_os_internal.eodhd_vintage_receipts)=2
    AND (SELECT count(*) FROM public.decision_radar_ingestion_receipts)=2
    AND (SELECT count(*) FROM public.decision_radar_scoped_raw_facts)=
        (SELECT sum(session_count) FROM investment_os_internal.eodhd_vintage_receipts)
    AND NOT EXISTS(SELECT 1 FROM public.decision_radar_scoped_raw_facts WHERE observed_value<>11)
    AND (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1
        WHERE status='VERIFIED_WRITTEN')=1
    AND (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1
        WHERE status='VERIFIED_NO_CHANGE')=3
    AND (SELECT sum(reserved_calls) FROM investment_os_internal.eodhd_quota_daily)=8
    AND NOT EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 e
        JOIN investment_os_internal.br_control_execution_v1 x USING(execution_id)
        JOIN investment_os_internal.br_bronze_capture_v1 b ON b.capture_id=e.capture_id
        WHERE NOT (b.retrieved_at<=e.retrieved_at AND b.recorded_at<=e.recorded_at
            AND e.recorded_at<=x.finished_at))
"""
    if query(cmd, assertion) != "t":
        raise ValueError("EODHD overlap final cardinality or PIT")
    print("PASS: EODHD five observed lock waits, final cardinality and PIT (synthetic private writer)")
