"""Concurrent claim test against the same disposable database and exact application DDL."""

import subprocess
from concurrent.futures import ThreadPoolExecutor


def concurrent_claim(cmd):
    # Synthetic token; no deployed role, real request or external network.
    setup = b"""
INSERT INTO investment_os_internal.br_control_execution_v1
    (execution_id,process_id,slot_at,request_id,claim_sha256,requested_at,expires_at)
VALUES ('00000000-0000-4000-8000-000000000001','B.TEST.CAPTURE.001',
    statement_timestamp(),2001,encode(sha256(convert_to(repeat('d',64),'UTF8')),'hex'),
    statement_timestamp(),statement_timestamp()+interval '2 minutes');
"""
    subprocess.run(cmd, input=setup, check=True, timeout=30)
    query = b"""
SELECT investment_os_internal.br_control_claim_execution_v1(
    '00000000-0000-4000-8000-000000000001','B.TEST.CAPTURE.001',repeat('d',64));
"""

    def invoke():
        result = subprocess.run(
            cmd + ["-qAt"], input=query, capture_output=True, check=True, timeout=30
        )
        return result.stdout.strip()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: invoke(), range(2)))
    if sorted(results) != [b"f", b"t"]:
        raise ValueError("Concurrent claim did not have exactly one winner")
    subprocess.run(
        cmd,
        input=b"DELETE FROM investment_os_internal.br_control_execution_v1 WHERE request_id=2001;",
        check=True,
        timeout=30,
    )
    print("PASS: two independent database sessions, exactly one successful claim")
