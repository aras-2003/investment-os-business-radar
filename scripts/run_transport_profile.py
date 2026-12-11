"""Offline transactional qualification; never connect to a real source."""

import argparse
import select
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def command(container):
    return [
        "docker",
        "exec",
        "-i",
        container,
        "psql",
        "-X",
        "-qAt",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        "postgres",
        "-d",
        "postgres",
    ]


def execute(container, sql, *, expected_failure=None):
    result = subprocess.run(
        command(container), input=sql, text=True, capture_output=True, timeout=20, check=False
    )
    if expected_failure:
        require(result.returncode != 0, "Injected failure was accepted")
        require(expected_failure in result.stderr, "Unexpected failure instead of injection")
    else:
        require(result.returncode == 0, "Synthetic PostgreSQL operation failed")
    return result.stdout.strip()


def attempt(
    container,
    slot,
    day,
    *,
    approved=True,
    due=True,
    smoke=False,
    fail_second=False,
    fail_log=False,
    rollback=False,
):
    settings = {
        "slot": slot,
        "day": day,
        "approved": approved,
        "due": due,
        "smoke": smoke,
        "fail_second": fail_second,
        "fail_log": fail_log,
    }
    prefix = "".join(
        f"SET LOCAL ci_transport.{key} = '{str(value).lower()}';\n"
        for key, value in settings.items()
    )
    body = (FIXTURES / "transport_profile_attempt.sql").read_text()
    end = "ROLLBACK;" if rollback else "COMMIT;"
    failure = "transport_timeout" if fail_second else "transport_mode" if fail_log else None
    return execute(
        container, "BEGIN;\n" + prefix + body + "\n" + end, expected_failure=failure
    )


def counts(container, attempts, requests):
    actual = execute(
        container,
        "SELECT (SELECT COUNT(*) FROM ci_transport.attempt),"
        " (SELECT COUNT(*) FROM ci_transport.request);",
    )
    require(actual == f"{attempts}|{requests}", "Unexpected persistent attempt/queue counts")
    bound = execute(
        container,
        """
        SELECT COUNT(*)
        FROM ci_transport.attempt AS a
        JOIN ci_transport.request AS h
            ON h.request_id = a.html_request_id
            AND h.slot_id = a.slot_id
            AND h.response_role = 'HTML'
        JOIN ci_transport.request AS p
            ON p.request_id = a.api_request_id
            AND p.slot_id = a.slot_id
            AND p.response_role = 'API';
        """,
    )
    require(bound == str(attempts), "Incorrect request ID or role binding")


def check_acl(container):
    result = execute(
        container,
        """
        SELECT COUNT(*)
        FROM pg_roles
        WHERE rolname IN ('anon', 'authenticated', 'service_role')
          AND NOT has_schema_privilege(rolname, 'ci_transport', 'USAGE')
          AND NOT has_table_privilege(rolname, 'ci_transport.attempt', 'SELECT,INSERT,UPDATE,DELETE')
          AND NOT has_table_privilege(rolname, 'ci_transport.request', 'SELECT,INSERT,UPDATE,DELETE');
        """,
    )
    require(result == "3", "Mock state exposed to API roles")
    result = execute(
        container,
        "SELECT COUNT(*) FROM pg_class WHERE relnamespace = 'ci_transport'::regnamespace"
        " AND relkind = 'r' AND relrowsecurity;",
    )
    require(result == "2", "Missing RLS in mock state")


def check_contention(container):
    with subprocess.Popen(
        command(container),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as holder:
        try:
            holder.stdin.write(
                "BEGIN; DO $$ BEGIN PERFORM pg_advisory_xact_lock(91003, 1); END $$;"
                " SELECT 'LOCKED';\n"
            )
            holder.stdin.flush()
            readable, _, _ = select.select([holder.stdout], [], [], 10)
            require(bool(readable), "Lock-holder readiness not confirmed")
            require(holder.stdout.readline().strip() == "LOCKED", "Lock not confirmed")
            require(attempt(container, 4, 2) == "BUSY", "Concurrent invocation was not blocked")
            counts(container, 3, 6)
            holder.communicate("ROLLBACK;\n", timeout=10)
            require(holder.returncode == 0, "Lock holder did not exit cleanly")
        finally:
            if holder.poll() is None:
                holder.kill()
                holder.communicate()
    require(attempt(container, 4, 2) == "REQUESTED", "Lock was not released")
    counts(container, 4, 8)


def run(container):
    execute(
        container, "BEGIN;\n" + (FIXTURES / "transport_profile_setup.sql").read_text() + "\nCOMMIT;"
    )
    check_acl(container)
    require(attempt(container, 1, 1, approved=False) == "BLOCKED_SOURCE_APPROVAL", "Approval")
    require(attempt(container, 1, 1, due=False) == "NOT_DUE", "Due")
    counts(container, 0, 0)
    require(attempt(container, 1, 1) == "REQUESTED", "First dispatch")
    counts(container, 1, 2)
    require(attempt(container, 1, 1) == "SLOT_ALREADY_ATTEMPTED", "Committed replay")
    counts(container, 1, 2)
    attempt(container, 2, 1, fail_second=True)
    counts(container, 1, 2)
    attempt(container, 2, 1, fail_log=True)
    counts(container, 1, 2)
    require(attempt(container, 2, 1, rollback=True) == "REQUESTED", "Explicit rollback setup")
    counts(container, 1, 2)
    require(attempt(container, 2, 1) == "REQUESTED", "Retry after rollback")
    counts(container, 2, 4)
    require(attempt(container, 3, 1) == "DAILY_REQUEST_CAP", "Daily cap")
    counts(container, 2, 4)
    require(attempt(container, 3, 1, smoke=True) == "REQUESTED", "Legacy smoke precedence")
    counts(container, 3, 6)
    require(attempt(container, 5, 1, smoke=True) == "DAILY_REQUEST_CAP", "One-time smoke")
    counts(container, 3, 6)
    check_contention(container)
    print("PASS: transport profile synthetic transaction, rollback, replay, cap, lock, ACL/RLS")
    print("PASS: distinct request ID binding and rollback on second enqueue or log failure")
    print("UNVERIFIED: actual transport adapter, pg_net, external delivery and retention")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True, choices=["radar-ci-postgres"])
    args = parser.parse_args()
    run(args.container)


if __name__ == "__main__":
    main()
