#!/usr/bin/env bash
# Standalone integrated G2 contention, synthetic dependencies, never a deployment.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
p02=6551508e9354c496ecb2f223586f91794ff8a1fc
p07=f7d629323d69fa69960a9770387851502c5ff968
for rev in "$p02" "$p07"; do
    git cat-file -e "$rev^{commit}" || {
        echo "Missing pinned commit $rev. Fetch origin branches first."
        exit 1
    }
done
printf 'P02=%s\nP07=%s\n' "$p02" "$p07"
image=postgres:17.12-bookworm
name="p02-etfiq-g2-$$"
db=p02_etfiq_g2_concurrency
docker image inspect "$image" --format '{{json .RepoDigests}}'
tmp="$(mktemp -d)"
trap 'docker rm -f "$name" >/dev/null 2>&1 || true; rm -rf "$tmp"' EXIT
docker run --detach --rm --pull=never --name "$name" --network none \
    --env POSTGRES_HOST_AUTH_METHOD=trust "$image" >/dev/null
test "$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$name")" = none
ready=0
for attempt in $(seq 1 60); do
    if docker exec "$name" pg_isready -U postgres -d postgres >/dev/null 2>&1; then
        ready=1
        break
    fi
    sleep 1
done
test "$ready" = 1
docker exec "$name" psql -X -q -v ON_ERROR_STOP=1 -U postgres -d postgres \
    -c 'CREATE ROLE anon NOLOGIN; CREATE ROLE authenticated NOLOGIN; CREATE ROLE service_role NOLOGIN;'
psql_ci() {
    docker exec -i "$name" psql -X -qAt -v ON_ERROR_STOP=1 -U postgres -d "$db" "$@"
}
show_files() {
    local rev="$1"
    shift
    for path in "$@"; do git show "$rev:$path" || return 1; printf '\n'; done
}
load_fixture() {
    cat tests/fixtures/p02_g2_concurrency_dependencies.sql
    show_files "$p02" tests/fixtures/etfiq_write_event_dependencies.sql \
        | sed -e 's/CREATE TEMP TABLE/CREATE TABLE/g' -e 's/ON COMMIT DROP//g' \
        -e 's/pg_temp\.br_bronze_retrieval_event_v1/investment_os_internal.br_bronze_retrieval_event_v1/g' \
        -e 's/pg_temp\./public./g'
    printf '%s\n' \
        'DROP TRIGGER etfiq_test_bind_receipt ON public.decision_radar_ingestion_receipts;' \
        'DROP FUNCTION public.decision_radar_occurrence_queue_v1(timestamptz);'
    cat tests/fixtures/p02_g2_concurrency_mocks.sql
    show_files "$p07" \
        business-radar/bronze/etfiq/computed_capture_v1.sql \
        business-radar/silver/etfiq/project_v1.sql \
        business-radar/silver/etfiq/bind_capture_v1.sql \
        business-radar/bronze/etfiq/response_evidence_v1.sql \
        business-radar/bronze/etfiq/store_computed_v1.sql \
        business-radar/bronze/etfiq/read_computed_v1.sql \
        business-radar/control-plane/audit/etfiq_terminal_guard_v1.sql
    show_files "$p02" \
        tests/fixtures/etfiq_prepare_response_scoped_candidate.sql \
        tests/fixtures/etfiq_dispatch_reservation_candidate.sql \
        tests/fixtures/etfiq_bind_event_missing_family_candidate.sql \
        business-radar/silver/etfiq/fact_matches_v1.sql \
        business-radar/silver/etfiq/receipt_notes_v1.sql \
        business-radar/silver/etfiq/verify_receipts_v1.sql \
        business-radar/silver/etfiq/write_event_v1.sql \
        tests/fixtures/etfiq_bind_page_receipt_candidate.sql
    show_files "$p07" \
        tests/fixtures/p07_etfiq_batch_scope_candidate.sql \
        tests/fixtures/p07_etfiq_capture_reserved_trusted_candidate.sql \
        tests/fixtures/p07_etfiq_page_transport_proof_candidate.sql \
        tests/fixtures/p07_etfiq_page_failure_attempt_candidate.sql \
        tests/fixtures/p07_etfiq_batch_receipts_candidate.sql \
        tests/fixtures/p07_etfiq_finalize_page_candidate.sql \
        tests/fixtures/p07_etfiq_transport_failure_scope_candidate.sql \
        tests/fixtures/p07_etfiq_bind_transport_failure_candidate.sql \
        tests/fixtures/p07_etfiq_finalize_transport_failure_candidate.sql \
        tests/fixtures/p07_etfiq_finalize_batch_candidate.sql
    cat tests/fixtures/p02_g2_concurrency_seed.sql
}
wait_for() {
    local query="$1"
    for attempt in $(seq 1 50); do
        if test "$(psql_ci -c "$query")" = 1; then return 0; fi
        sleep 0.1
    done
    return 1
}
run_pair() {
    local phase="$1" mode="$2" a_sql b_sql a b
    a_sql="SELECT public.p02_g2_test_page_v1();"
    b_sql="$a_sql"
    if test "$phase" = batch; then
        a_sql="SELECT public.p02_g2_test_batch_v1();"
        b_sql="$a_sql"
    elif test "$phase" = cross; then
        b_sql="SELECT public.p02_g2_test_batch_v1();"
    fi
    {
        printf '%s\n' 'BEGIN;' "SET LOCAL application_name='p02_g2_a';" \
            "SET LOCAL lock_timeout='15s';" "SET LOCAL statement_timeout='25s';" \
            "$a_sql" 'SELECT pg_sleep(8);' "$mode;"
    } | psql_ci >"$tmp/a.json" &
    a=$!
    wait_for "SELECT count(*) FROM pg_stat_activity
        WHERE application_name='p02_g2_a' AND wait_event='PgSleep'" || {
        wait "$a" || true
        cat "$tmp/a.json"
        echo 'FAIL: A did not hold transaction'
        return 1
    }
    {
        printf '%s\n' 'BEGIN;' "SET LOCAL application_name='p02_g2_b';" \
            "SET LOCAL lock_timeout='15s';" "SET LOCAL statement_timeout='25s';" "$b_sql" 'COMMIT;'
    } | psql_ci >"$tmp/b.json" &
    b=$!
    wait_for "SELECT count(*) FROM pg_stat_activity
        WHERE application_name='p02_g2_b' AND wait_event_type='Lock' AND wait_event='advisory'
            AND EXISTS (SELECT 1 FROM pg_stat_activity
                WHERE application_name='p02_g2_a' AND wait_event='PgSleep')" || {
        wait "$a" || true; wait "$b" || true
        echo 'FAIL: no actual overlapping advisory lock wait'
        return 1
    }
    wait "$a"
    wait "$b"
    python3 - "$phase" "$mode" "$tmp/a.json" "$tmp/b.json" <<'PY'
import json
import pathlib
import sys

phase, mode, a_path, b_path = sys.argv[1:]
def result(path):
    rows = [line for line in pathlib.Path(path).read_text().splitlines() if line.startswith("{")]
    assert len(rows) == 1, rows
    return json.loads(rows[0])

a, b = result(a_path), result(b_path)
assert a["status"] == "FINALIZED", a
if phase != "batch":
    assert a["inserted"] == 3, a
if phase == "page":
    if mode == "commit":
        assert b["status"] == "ALREADY_TERMINAL" and b["state"] == "SUCCEEDED", b
    else:
        assert b["status"] == "FINALIZED" and b["inserted"] == 3, b
elif phase == "batch":
    assert a["batch_status"] == "PARTIAL" and a["failures"] == 1, a
    assert b["status"] == ("ALREADY_FINALIZED" if mode == "commit" else "FINALIZED"), b
    assert b["batch_status"] == "PARTIAL", b
else:
    if mode == "commit":
        assert b["status"] == "FINALIZED" and b["batch_status"] == "PARTIAL", b
    else:
        assert b["status"] == "NOT_FINALIZED", b
print(f"PASS: {phase}/{mode} actual overlapping advisory wait; A={a['status']} B={b['status']}")
PY
}
for phase in page batch cross; do
    for mode in commit rollback; do
        docker exec "$name" createdb -U postgres "$db"
        load_fixture | psql_ci --single-transaction
        test "$(psql_ci -c "SELECT public.p02_g2_test_failure_v1()->>'status'")" = FINALIZED_FAILURE
        if test "$phase" = batch; then
            test "$(psql_ci -c "SELECT public.p02_g2_test_page_v1()->>'status'")" = FINALIZED
        fi
        run_pair "$phase" "$mode"
        if test "$phase" = page; then
            test "$(psql_ci -c "SELECT public.p02_g2_test_batch_v1()->>'status'")" = FINALIZED
        elif test "$phase" = cross && test "$mode" = rollback; then
            test "$(psql_ci -c "SELECT public.p02_g2_test_page_v1()->>'status'")" = FINALIZED
            test "$(psql_ci -c "SELECT public.p02_g2_test_batch_v1()->>'status'")" = FINALIZED
        fi
        test "$(psql_ci -c "SELECT public.p02_g2_test_counts_v1()")" = t
        test "$(psql_ci -c "SELECT public.p02_g2_test_batch_v1()->>'status'")" = ALREADY_FINALIZED
        test "$(psql_ci -c "SELECT public.p02_g2_test_counts_v1()")" = t
        echo "PASS: $phase/$mode 3 facts, 4 receipts, 1 attempt, 1 event, zero archives"
        docker exec "$name" dropdb -U postgres "$db"
    done
done
echo 'PASS_P02_G2_CONCURRENCY: 6/6 synthetic integrated page/batch/cross cases'
