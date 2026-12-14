#!/usr/bin/env bash
# TEST evidence branch only. Existing offline CI container; no production access.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
name="$1"
db=p02_canonical_concurrency
test "$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$name")" = none
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
docker inspect -f '{{.Image}}' "$name"
python3 - "$tmp/setup.sql" <<'PY'
import hashlib
import json
import pathlib
import sys

main = "3381cc1ec49d9b9869eaba8ba2333c14fa483d9f"
bundle = json.loads(pathlib.Path("tests/fixtures/p02_canonical_concurrency_candidates.json").read_text())
assert bundle["main"] == main
sources = {}
for item in bundle["sources"]:
    raw = item["sql"].encode()
    blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    assert blob == item["blob"], item["name"]
    assert item["name"] not in sources
    sources[item["name"]] = item["sql"]
ledger = json.loads(pathlib.Path("architecture/migrations.json").read_text())["migrations"]
ids = ["BR-B-SHARED-01","BR-B-SHARED-02","BR-B-SHARED-03","BR-B-SHARED-04","BR-B-SHARED-05","BR-B-SHARED-06","BR-B-SHARED-07","BR-B-SHARED-08","BR-C-SHARED-02","BR-C-SHARED-08","BR-C-SHARED-11","BR-C-SHARED-14","BR-C-RETRIEVAL-01","BR-C-ETFIQ-GUARD-01","BR-B-ETFIQ-01","BR-B-ETFIQ-02","BR-S-ETFIQ-01","BR-S-ETFIQ-02","BR-B-ETFIQ-03","BR-B-ETFIQ-04","BR-C-ETFIQ-BATCHSCOPE-01","BR-S-ETFIQ-FACTMATCH-01","BR-S-ETFIQ-RECEIPTNOTES-01","BR-S-ETFIQ-VERIFYRECEIPTS-01","BR-C-ETFIQ-EVENTBIND-01","BR-C-ETFIQ-PAGERECEIPT-01","BR-C-ETFIQ-WRITE-01","BR-C-ETFIQ-PREPARE-01","BR-C-ETFIQ-PROOF-01","BR-C-ETFIQ-RECEIPTSET-01","BR-C-ETFIQ-FAILSCOPE-01","BR-C-ETFIQ-FAILURE-01","BR-C-ETFIQ-AUDIT-01","BR-C-ETFIQ-MONITOR-01"]
canonical = []
for migration_id in ids:
    entry, = [e for e in ledger if e["id"] == migration_id]
    raw = pathlib.Path(entry["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == entry["sha256"], migration_id
    canonical.append(raw.decode())
# Reuse former synthetic tables, but remove their three approximated core tables.
old = sources["p02_g2_concurrency_dependencies.sql"]
start = old.index("CREATE TABLE radar_runtime.etfiq_fetch_log")
dep = "CREATE SCHEMA investment_os_internal;\nCREATE SCHEMA radar_runtime;\n" + old[start:]
app = sources["etfiq_write_event_dependencies.sql"]
app = app.replace("CREATE TEMP TABLE", "CREATE TABLE").replace("ON COMMIT DROP", "")
app = app.replace("pg_temp.br_bronze_retrieval_event_v1", "investment_os_internal.br_bronze_retrieval_event_v1")
app = app.replace("pg_temp.", "public.")
# The old mock receipt trigger and queue are not the code under test.
app += "\nDROP TRIGGER etfiq_test_bind_receipt ON public.decision_radar_ingestion_receipts;\n"
app += "DROP FUNCTION public.decision_radar_occurrence_queue_v1(timestamptz);\n"
candidate_names = [
    "etfiq_dispatch_reservation_candidate.sql",
    "p07_etfiq_capture_reserved_trusted_candidate.sql",
    "p07_etfiq_finalize_page_candidate.sql",
    "p07_etfiq_finalize_transport_failure_candidate.sql",
    "p07_etfiq_page_failure_attempt_candidate.sql",
    "p07_etfiq_finalize_batch_candidate.sql",
]
chunks = [
    "SET TIME ZONE 'UTC'; SET DateStyle TO 'ISO, YMD';",
    dep,
    *canonical,
    app,
    sources["p02_g2_concurrency_mocks.sql"],
    *(sources[n] for n in candidate_names),
    sources["p02_g2_concurrency_seed.sql"],
]
pathlib.Path(sys.argv[1]).write_text("\n".join(chunks))
print(f"P02 canonical main={main}; {len(canonical)} ledger digests and {len(sources)} candidate blobs verified")
PY
psql_ci() {
    docker exec -i "$name" psql -X -qAt -v ON_ERROR_STOP=1 -U postgres -d "$db" "$@"
}
load_fixture() {
    cat "$tmp/setup.sql"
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
echo 'PASS_P02_CANONICAL_G2_CONCURRENCY: 6/6 actual overlap, exact canonical schema/runtime, synthetic parser/queue'
