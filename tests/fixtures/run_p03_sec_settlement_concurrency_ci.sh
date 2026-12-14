#!/usr/bin/env bash
# Branch-only evidence. Reuse the offline PostgreSQL container; never target TEST/PROD.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
name="$1"
db=p03_sec_concurrency
test "$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$name")" = none
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
docker inspect -f '{{.Image}}' "$name"
python3 - "$tmp/setup.sql" <<'PY'
import hashlib
import json
import pathlib
import sys

ledger = json.loads(pathlib.Path("architecture/migrations.json").read_text())["migrations"]
chunks = ["CREATE SCHEMA investment_os_internal; SET TIME ZONE 'UTC';"]
for mid in ("BR-B-SEC-EVIDENCE-01", "BR-B-SEC-INDEX-DECODE-01", "BR-S-SEC-INDEX-PROJECT-01"):
    item, = [e for e in ledger if e["id"] == mid]
    raw = pathlib.Path(item["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == item["sha256"], mid
    chunks.append(raw.decode())
chunks.append(pathlib.Path("tests/fixtures/p03_sec_settlement_concurrency.sql").read_text())
pathlib.Path(sys.argv[1]).write_text("\n".join(chunks))
print("PASS: three exact ledger SQL SHA256 pins")
PY
psql_ci() {
    docker exec -i "$name" psql -X -qAt -v ON_ERROR_STOP=1 -U postgres -d "$db" "$@"
}
wait_for() {
    local query="$1"
    for attempt in $(seq 1 50); do
        if test "$(psql_ci -c "$query")" = 1; then return 0; fi
        sleep 0.1
    done
    return 1
}
cutoff="TIMESTAMPTZ '2026-12-14 09:01:00+00'"
run_pair() {
    local phase="$1" mode="$2" second=101 expected=1 result=ALREADY_TERMINAL a b
    if test "$phase" = cross; then
        second=102
        result=FINALIZED
        if test "$mode" = COMMIT; then expected=2; fi
    elif test "$mode" = ROLLBACK; then result=FINALIZED; fi
    docker exec "$name" createdb -U postgres "$db"
    psql_ci --single-transaction < "$tmp/setup.sql"
    {
        printf '%s\n' 'BEGIN;' "SET LOCAL application_name='p03_test_a';" \
            "SET LOCAL lock_timeout='15s';" "SET LOCAL statement_timeout='25s';" \
            "SELECT p03_test.settle(101,$cutoff);" 'SELECT pg_sleep(8);' "$mode;"
    } | psql_ci >"$tmp/a.txt" &
    a=$!
    wait_for "SELECT count(*) FROM pg_stat_activity
        WHERE application_name='p03_test_a' AND wait_event='PgSleep'" || {
        wait "$a" || true
        cat "$tmp/a.txt"
        echo 'FAIL: A did not hold transaction'
        return 1
    }
    {
        printf '%s\n' 'BEGIN;' "SET LOCAL application_name='p03_test_b';" \
            "SET LOCAL lock_timeout='15s';" "SET LOCAL statement_timeout='25s';" \
            "SELECT p03_test.settle($second,$cutoff);" 'COMMIT;'
    } | psql_ci >"$tmp/b.txt" &
    b=$!
    wait_for "SELECT count(*) FROM pg_stat_activity b
        JOIN pg_stat_activity a ON a.pid=ANY(pg_blocking_pids(b.pid))
        WHERE b.application_name='p03_test_b' AND b.wait_event_type='Lock'
            AND a.application_name='p03_test_a' AND a.wait_event='PgSleep'" || {
        wait "$a" || true; wait "$b" || true
        echo 'FAIL: no actual overlapping lock wait'
        return 1
    }
    wait "$a"
    wait "$b"
    test "$(grep -c '^FINALIZED$' "$tmp/a.txt")" = 1
    test "$(grep -c "^$result$" "$tmp/b.txt")" = 1
    test "$(psql_ci -c "SELECT p03_test.counts($expected)")" = t
    test "$(psql_ci -c "SELECT p03_test.settle($second,$cutoff)")" = ALREADY_TERMINAL
    test "$(psql_ci -c "SELECT p03_test.counts($expected)")" = t
    test "$(psql_ci -c "SELECT p03_test.settle(103,$cutoff)")" = ADAPTER_REJECTED
    test "$(psql_ci -c "UPDATE p03_test.authority SET enabled=false; SELECT p03_test.settle(104,$cutoff)")" = AUTHORIZATION_REVOKED
    test "$(psql_ci -c "UPDATE p03_test.authority SET enabled=true; SELECT p03_test.settle(105,$cutoff)")" = ADAPTER_REJECTED
    test "$(psql_ci -c "SELECT p03_test.counts($expected)")" = t
    test "$(psql_ci -c "SELECT count(*) FROM p03_test.reservation WHERE state='FAILED'")" = 3
    echo "PASS: $phase/$mode actual overlapping lock wait; A=FINALIZED B=$result; 1 capture, $expected events/checks, 3 rejected"
    docker exec "$name" dropdb -U postgres "$db"
}
for phase in same cross; do
    for mode in COMMIT ROLLBACK; do
        run_pair "$phase" "$mode"
    done
done
echo 'PASS_P03_SEC_SETTLEMENT_CONCURRENCY: 4/4 observed overlap, exact three atoms, synthetic persistence only'
