"""Two-session contention on the exact registered ETFIQ split; disposable CI only."""

import subprocess
import time
from concurrent.futures import ThreadPoolExecutor


def run(container, cmd, chunks, guard, successor):
    """Clone the synthetic schema, seed one bound receipt, prove lock wait and replay."""
    db = "etfiq_attempt_contention"
    # The exact original parity fixture is already digest-verified by the caller.
    marker = b"    result:=investment_os_internal.br_etfiq_record_page_failure_attempt_v1(rid);"
    fixture = chunks[-2]
    if fixture.count(marker) != 1:
        raise ValueError("Unverified ETFIQ contention seed anchor")
    seed = fixture.split(marker)[0] + b"END;\n$test$;\n"
    subprocess.run(
        ["docker", "exec", container, "createdb", "-U", "postgres", "-T", cmd[-1], db],
        check=True,
        timeout=30,
    )
    test_cmd = [*cmd[:-1], db]
    try:
        # No commit to the original admission DB; the clone holds only synthetic data.
        subprocess.run(
            test_cmd,
            input=b"\n".join([*chunks[1:-2], guard, successor, seed]),
            check=True,
            timeout=30,
        )
        call = b"""
SET LOCAL application_name='p02_split_contention';
SELECT investment_os_internal.br_etfiq_record_page_failure_attempt_v1(receipt_id)->>'status'
FROM public.decision_radar_ingestion_receipts WHERE indicator_code='DR_EQ_VOO_TR1W';
SELECT pg_sleep(1.5);
"""
        waiting = b"""
SELECT count(*) FROM pg_stat_activity
WHERE application_name='p02_split_contention'
  AND datname=current_database() AND wait_event_type='Lock' AND wait_event='advisory';
"""

        def query(sql):
            result = subprocess.run(
                test_cmd + ["-qAt"], input=sql, capture_output=True, check=True, timeout=30
            )
            return result.stdout.strip()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(query, call) for _ in range(2)]
            observed = False
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline and not all(job.done() for job in jobs):
                if int(query(waiting)) > 0:
                    observed = True
                    break
                time.sleep(0.05)
            results = sorted(job.result() for job in jobs)
        if not observed or results != [b"ALREADY_RECORDED", b"RECORDED"]:
            raise ValueError("ETFIQ split contention did not prove advisory wait and exact replay")
        verify = b"""
SELECT count(*)=1 AND count(*) FILTER (WHERE occurrence_id=41
    AND binding_kind='BOUND_SOURCE_FAILURE' AND archive_run_key IS NULL)=1
FROM public.decision_radar_occurrence_attempts;
"""
        if query(verify) != b"t":
            raise ValueError("ETFIQ split contention duplicated the occurrence-attempt ledger")
        print("PASS: ETFIQ split concurrent advisory wait, one write and exact replay")
    finally:
        subprocess.run(
            ["docker", "exec", container, "dropdb", "-U", "postgres", db],
            check=True,
            timeout=30,
        )
