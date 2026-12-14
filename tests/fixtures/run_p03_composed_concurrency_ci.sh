#!/usr/bin/env bash
# Evidence only: disposable offline database; synthetic legacy writer, not actual hosted writer.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
name="$1"
db=p03_composed_concurrency
test "$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$name")" = none
tmp="$(mktemp -d)"
created=0
cleanup() {
    if test "$created" = 1; then
        docker exec "$name" dropdb --force -U postgres "$db" || true
    fi
    rm -rf "$tmp"
}
trap cleanup EXIT
python3 - "$tmp/setup.sql" <<'PY'
import hashlib
import json
import pathlib
import sys

ledger = json.loads(pathlib.Path("architecture/migrations.json").read_text())["migrations"]
ids = [
    "BR-B-SHARED-01", "BR-B-SHARED-08", "BR-C-SHARED-02",
    "BR-C-SHARED-08", "BR-C-SHARED-11", "BR-C-SHARED-14", "BR-C-RETRIEVAL-01",
    "BR-B-SEC-INDEX-DECODE-01", "BR-S-SEC-INDEX-PROJECT-01", "BR-B-SEC-EVIDENCE-01",
]
chunks = [
    "SET TIME ZONE 'UTC'; CREATE SCHEMA p03_pkg_rehearsal;",
    "REVOKE ALL ON SCHEMA p03_pkg_rehearsal FROM PUBLIC, anon, authenticated, service_role;",
]
for mid in ids:
    entry, = [e for e in ledger if e["id"] == mid]
    raw = pathlib.Path(entry["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == entry["sha256"], mid
    chunks.append(raw.decode().replace("investment_os_internal.", "p03_pkg_rehearsal."))
for name in (
    "p03_shared_capture_scope_rehearsal.sql",
    "p03_shared_execution_scope_rehearsal.sql",
    "p03_shared_lineage_guards_rehearsal.sql",
    "p03_sec_finalizer_dependencies.sql",
):
    chunks.append(pathlib.Path("tests/fixtures", name).read_text())
# Explicit synthetic signature-compatible writer; no claim of actual hosted writer parity.
chunks.append("""
CREATE FUNCTION p03_pkg_rehearsal.sec_record_index(
    b text, d date, u text, src int, parsed int, scoped int, candidates jsonb
) RETURNS jsonb LANGUAGE sql SECURITY INVOKER SET search_path='' AS $$
    INSERT INTO p03_pkg_rehearsal.sec_daily_index_checks
        (index_date,capture_batch,source_url,checked_at,source_row_count,
         parsed_row_count,all_scope_row_count,scope,candidates)
    VALUES(d,b,u,clock_timestamp(),src,parsed,scoped,
        (SELECT jsonb_agg(to_jsonb(s)) FROM p03_pkg_rehearsal.sec_scope s),candidates)
    RETURNING jsonb_build_object('status','RECORDED')
$$;
REVOKE ALL ON FUNCTION p03_pkg_rehearsal.sec_record_index(text,date,text,int,int,int,jsonb)
    FROM PUBLIC, anon, authenticated, service_role;
""")
chunks.append(pathlib.Path("tests/fixtures/p03_sec_finalizer_rehearsal.sql").read_text())
assertions = pathlib.Path("tests/fixtures/p03_sec_finalizer_assertions.sql").read_text()
seed, sep, body = assertions.partition("DO $test$")
assert sep and body
chunks.append(seed)
pathlib.Path(sys.argv[1]).write_text("\n".join(chunks))
pathlib.Path(sys.argv[1]).with_name("assertions.sql").write_text(sep + body)
print("PASS: ten exact canonical ledger SHA256 pins")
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
settle() {
    printf "SELECT p03_pkg_rehearsal.sec_finalize(execution_id,requested_at+interval '1 minute') "
    printf "FROM p03_pkg_rehearsal.br_control_execution_v1 WHERE request_id=%s;\n" "$1"
}
counts() {
    psql_ci -c "SELECT ROW(
        (SELECT count(*) FROM p03_pkg_rehearsal.br_bronze_capture_v1),
        (SELECT count(*) FROM p03_pkg_rehearsal.br_bronze_retrieval_event_v1),
        (SELECT count(*) FROM p03_pkg_rehearsal.sec_daily_index_checks),
        (SELECT count(*) FROM p03_pkg_rehearsal.br_control_execution_v1 WHERE state='SUCCEEDED'),
        (SELECT count(*) FROM p03_pkg_rehearsal.sec_index_fetch_log WHERE status='VERIFIED')
    )=ROW(1::bigint,$1::bigint,$1::bigint,$1::bigint,$1::bigint)"
}
run_pair() {
    local phase="$1" mode="$2" second=101 expected=1 result=ALREADY_TERMINAL a b
    if test "$phase" = cross; then
        second=102
        result=FINALIZED
        if test "$mode" = COMMIT; then expected=2; fi
    elif test "$mode" = ROLLBACK; then result=FINALIZED; fi
    docker exec "$name" createdb -U postgres "$db"
    created=1
    psql_ci --single-transaction < "$tmp/setup.sql"
    {
        printf '%s\n' 'BEGIN;' "SET LOCAL application_name='p03_composed_a';" \
            "SET LOCAL lock_timeout='15s';" "SET LOCAL statement_timeout='25s';"
        settle 101
        printf '%s\n' 'SELECT pg_sleep(8);' "$mode;"
    } | psql_ci >"$tmp/a.txt" &
    a=$!
    wait_for "SELECT count(*) FROM pg_stat_activity
        WHERE application_name='p03_composed_a' AND wait_event='PgSleep'" || {
        wait "$a" || true
        cat "$tmp/a.txt"
        echo 'FAIL: first settlement did not hold transaction'
        return 1
    }
    {
        printf '%s\n' 'BEGIN;' "SET LOCAL application_name='p03_composed_b';" \
            "SET LOCAL lock_timeout='15s';" "SET LOCAL statement_timeout='25s';"
        settle "$second"
        printf '%s\n' 'COMMIT;'
    } | psql_ci >"$tmp/b.txt" &
    b=$!
    wait_for "SELECT count(*) FROM pg_stat_activity b
        JOIN pg_stat_activity a ON a.pid=ANY(pg_blocking_pids(b.pid))
        WHERE b.application_name='p03_composed_b' AND b.wait_event_type='Lock'
            AND a.application_name='p03_composed_a' AND a.wait_event='PgSleep'" || {
        wait "$a" || true; wait "$b" || true
        echo 'FAIL: no actual overlapping lock wait'
        return 1
    }
    wait "$a"
    wait "$b"
    test "$(grep -c '^FINALIZED$' "$tmp/a.txt")" = 1
    test "$(grep -c "^$result$" "$tmp/b.txt")" = 1
    test "$(counts "$expected")" = t
    test "$(settle "$second" | psql_ci)" = ALREADY_TERMINAL
    test "$(counts "$expected")" = t
    test "$(psql_ci -c "SELECT count(*) FROM p03_pkg_rehearsal.br_control_execution_v1 e
        JOIN p03_pkg_rehearsal.br_bronze_retrieval_event_v1 evt USING(execution_id)
        JOIN p03_pkg_rehearsal.br_bronze_capture_v1 c USING(capture_id)
        JOIN p03_pkg_rehearsal.sec_index_fetch_log l ON l.request_id=e.request_id
        WHERE e.state='SUCCEEDED' AND e.result_ref=c.capture_id
            AND evt.control_request_id=e.request_id AND evt.response_sha256=c.body_sha256
            AND l.response_hash=md5(convert_from(c.body,'UTF8'))")" = "$expected"
    echo "PASS: composed $phase/$mode observed blocking PID; A=FINALIZED B=$result; events=$expected"
    docker exec "$name" dropdb -U postgres "$db"
    created=0
}
run_scope_insert() {
    local a b
    docker exec "$name" createdb -U postgres "$db"
    created=1
    psql_ci --single-transaction < "$tmp/setup.sql"
    {
        printf '%s\n' 'BEGIN;' "SET LOCAL application_name='p03_scope_a';" \
            "SET LOCAL lock_timeout='15s';" "SET LOCAL statement_timeout='25s';"
        settle 101
        printf '%s\n' 'SELECT pg_sleep(8);' 'COMMIT;'
    } | psql_ci >"$tmp/scope_a.txt" &
    a=$!
    wait_for "SELECT count(*) FROM pg_stat_activity
        WHERE application_name='p03_scope_a' AND wait_event='PgSleep'" || {
        wait "$a" || true
        cat "$tmp/scope_a.txt"
        return 1
    }
    {
        printf '%s\n' 'BEGIN;' "SET LOCAL application_name='p03_scope_b';" \
            "SET LOCAL lock_timeout='15s';" "SET LOCAL statement_timeout='25s';"
        printf '%s\n' "INSERT INTO p03_pkg_rehearsal.sec_scope VALUES
            ('0000000003','SYNTH3','00000000-0000-0000-0000-000000000003');" 'COMMIT;'
    } | psql_ci >"$tmp/scope_b.txt" &
    b=$!
    wait_for "SELECT count(*) FROM pg_stat_activity b
        JOIN pg_stat_activity a ON a.pid=ANY(pg_blocking_pids(b.pid))
        JOIN pg_locks l ON l.pid=b.pid AND NOT l.granted
        WHERE b.application_name='p03_scope_b' AND a.application_name='p03_scope_a'
            AND l.relation='p03_pkg_rehearsal.sec_scope'::regclass
            AND l.mode='RowExclusiveLock'" || {
        wait "$a" || true; wait "$b" || true
        echo 'FAIL: concurrent scope insert did not wait for finalizer'
        return 1
    }
    wait "$a"
    wait "$b"
    test "$(grep -c '^FINALIZED
    for mode in COMMIT ROLLBACK; do
        run_pair "$phase" "$mode"
    done
done
run_scope_insert
echo 'PASS_P03_COMPOSED_CONCURRENCY: 5/5 overlap, ten exact atoms, synthetic writer only'
 "$tmp/scope_a.txt")" = 1
    test "$(counts 1)" = t
    test "$(psql_ci -c "SELECT count(*) FROM p03_pkg_rehearsal.sec_scope")" = 3
    test "$(psql_ci -c "SELECT jsonb_array_length(scope)
        FROM p03_pkg_rehearsal.sec_daily_index_checks WHERE capture_batch='SYNTH-101'")" = 2
    test "$(settle 102 | psql_ci)" = FINALIZED
    test "$(counts 2)" = t
    test "$(psql_ci -c "SELECT jsonb_array_length(scope)
        FROM p03_pkg_rehearsal.sec_daily_index_checks WHERE capture_batch='SYNTH-102'")" = 3
    echo 'PASS_P03_SCOPE_INSERT: observed relation lock, old and new snapshots, one canonical capture'
    docker exec "$name" dropdb -U postgres "$db"
    created=0
}
# Run sequential integrity assertions in a fresh database as well as overlap cases.
docker exec "$name" createdb -U postgres "$db"
created=1
psql_ci --single-transaction < "$tmp/setup.sql"
psql_ci --single-transaction < "$tmp/assertions.sql"
docker exec "$name" dropdb -U postgres "$db"
created=0
echo 'PASS_P03_COMPOSED_ASSERTIONS: sequential failure, retention and replay checks'
for phase in same cross; do
    for mode in COMMIT ROLLBACK; do
        run_pair "$phase" "$mode"
    done
done
echo 'PASS_P03_COMPOSED_CONCURRENCY: 4/4 overlap, ten exact atoms, synthetic writer only'
