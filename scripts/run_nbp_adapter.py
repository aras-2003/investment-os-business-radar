"""Run the actual enqueue candidate against an offline PostgreSQL test double."""

import select
import subprocess

from scripts.run_transport_profile import FIXTURES, command, execute, require


def attempt(
    container,
    slot,
    day=1,
    *,
    approved=True,
    due=True,
    smoke=False,
    fail_second=False,
    fail_log=False,
    rollback=False,
):
    as_of = f"2026-01-{day:02d}T12:{slot:02d}:01+01:00"
    floor = f"2026-01-{day:02d}T12:{slot:02d}:00+01:00"
    occurrence = "999" if fail_log else "1" if due else "NULL"
    sql = f"""
    BEGIN;
    SET LOCAL ci_adapter.as_of = '{as_of}';
    SET LOCAL ci_adapter.fail_second = '{str(fail_second).lower()}';
    SELECT investment_os_internal.br_bronze_nbp_enqueue_pair_v1(
        '{as_of}', '{floor}', {occurrence}, {str(approved).lower()}, {str(smoke).lower()}
    );
    {"ROLLBACK" if rollback else "COMMIT"};
    """
    failure = "adapter_timeout" if fail_second else "adapter_log_failure" if fail_log else None
    return execute(container, sql, expected_failure=failure)


def counts(container, attempts):
    result = execute(
        container,
        """
        SELECT
            (SELECT COUNT(*) FROM radar_runtime.nbp_fetch_log),
            (SELECT COUNT(*) FROM net.mock_queue),
            (SELECT COUNT(*)
             FROM radar_runtime.nbp_fetch_log l
             JOIN net.mock_queue h ON h.request_id = l.html_request_id
             JOIN net.mock_queue a ON a.request_id = l.api_request_id
             WHERE h.url = 'https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/'
               AND a.url = 'https://api.nbp.pl/api/exchangerates/rates/a/usd/?format=json'
               AND h.timeout_ms = 15000 AND a.timeout_ms = 15000
               AND h.request_id <> a.request_id)
        """,
    )
    require(
        result == f"{attempts}|{2 * attempts}|{attempts}", "Queue/log binding or count mismatch"
    )


def contention(container):
    with subprocess.Popen(
        command(container),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as holder:
        try:
            holder.stdin.write(
                "BEGIN; DO $$ BEGIN PERFORM pg_advisory_xact_lock("
                "hashtextextended('radar_runtime.nbp_tick_v1',0)); END $$;"
                " SELECT 'LOCKED';\n"
            )
            holder.stdin.flush()
            readable, _, _ = select.select([holder.stdout], [], [], 10)
            require(bool(readable), "Lock readiness")
            require(holder.stdout.readline().strip() == "LOCKED", "Lock not confirmed")
            require(attempt(container, 4, day=2) == "BUSY", "Concurrent invocation")
            counts(container, 3)
            holder.communicate("ROLLBACK;\n", timeout=10)
            require(holder.returncode == 0, "Lock holder failed")
        finally:
            if holder.poll() is None:
                holder.kill()
                holder.communicate()
    require(attempt(container, 4, day=2) == "REQUESTED", "Lock release")
    counts(container, 4)


def run(container):
    execute(container, (FIXTURES / "nbp_adapter_mock.sql").read_text())
    execute(container, (FIXTURES / "nbp_adapter_candidate.sql").read_text())
    require(attempt(container, 1, approved=False) == "BLOCKED_SOURCE_APPROVAL", "Approval")
    require(attempt(container, 1, due=False) == "NOT_DUE", "Not due")
    counts(container, 0)
    require(attempt(container, 1) == "REQUESTED", "First dispatch")
    counts(container, 1)
    require(attempt(container, 1) == "SLOT_ALREADY_ATTEMPTED", "Duplicate")
    counts(container, 1)
    attempt(container, 2, fail_second=True)
    counts(container, 1)
    attempt(container, 2, fail_log=True)
    counts(container, 1)
    require(attempt(container, 2, rollback=True) == "REQUESTED", "Explicit rollback")
    counts(container, 1)
    require(attempt(container, 2) == "REQUESTED", "Retry after rollback")
    counts(container, 2)
    require(attempt(container, 3) == "DAILY_REQUEST_CAP", "Cap")
    require(attempt(container, 3, smoke=True) == "SMOKE_REQUESTED", "Smoke precedence")
    counts(container, 3)
    require(attempt(container, 5, smoke=True) == "DAILY_REQUEST_CAP", "One-time smoke")
    counts(container, 3)
    contention(container)
    acl = execute(
        container,
        """
        SELECT COUNT(*) FROM pg_roles
        WHERE rolname IN ('anon', 'authenticated', 'service_role')
          AND NOT has_function_privilege(
            rolname,
            'investment_os_internal.br_bronze_nbp_enqueue_pair_v1(timestamptz,timestamptz,bigint,boolean,boolean)',
            'EXECUTE'
          );
        """,
    )
    require(acl == "3", "Candidate API ACL")
    print("PASS: actual candidate offline queue/log, rollback, replay, cap, lock, ACL")
    print("UNVERIFIED: actual pg_net, authoritative caller, runtime parity and retention")


if __name__ == "__main__":
    run("radar-ci-postgres")
