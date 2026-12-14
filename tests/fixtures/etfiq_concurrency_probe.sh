#!/usr/bin/env bash
# Offline-only two-session writer test. The disposable fixture DB must be pre-seeded.
set -euo pipefail

name="${1:?offline CI container required}"
mode="${2:?commit or rollback required}"
case "$mode" in
    commit|rollback) ;;
    *) echo "Invalid transaction mode"; exit 1 ;;
esac
test "$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$name")" = none
db=p02_etfiq_concurrency
psql_ci() {
    docker exec -i "$name" psql -X -qAt -v ON_ERROR_STOP=1 -U postgres -d "$db" "$@"
}
test "$(psql_ci -c "SELECT current_database()")" = "$db"
test "$(psql_ci -c "
    SELECT count(*)=1 AND bool_and(jsonb_array_length(targets)=3)
    FROM public.etfiq_concurrency_input
")" = t
test "$(psql_ci -c "
    SELECT NOT EXISTS (SELECT 1 FROM public.market_observations)
       AND NOT EXISTS (SELECT 1 FROM public.decision_radar_ingestion_receipts)
")" = t

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# A performs the exact candidate write and retains the actual transaction locks.
{
    printf '%s\n' "BEGIN;" "SET LOCAL application_name='p02_etfiq_writer_a';"
    printf '%s\n' "SET LOCAL lock_timeout='15s';" "SET LOCAL statement_timeout='25s';"
    printf '%s\n' "
        SELECT investment_os_internal.br_silver_etfiq_write_event_v1(execution_id,targets)
        FROM public.etfiq_concurrency_input;
        SELECT pg_sleep(8);
    " "$mode;"
} | psql_ci >"$tmp/a.json" &
a=$!

# Observe A actually holding the transaction, then start B on the same writer.
ready=0
for attempt in $(seq 1 50); do
    if test "$(psql_ci -c "
        SELECT count(*) FROM pg_stat_activity
        WHERE application_name='p02_etfiq_writer_a' AND wait_event='PgSleep'
    ")" = 1; then
        ready=1
        break
    fi
    sleep 0.1
done
if test "$ready" != 1; then
    wait "$a" || true
    echo "FAIL: writer A did not reach transaction hold"
    exit 1
fi
psql_ci >"$tmp/b.json" <<'SQL' &
BEGIN;
SET LOCAL application_name='p02_etfiq_writer_b';
SET LOCAL lock_timeout='15s';
SET LOCAL statement_timeout='25s';
SELECT investment_os_internal.br_silver_etfiq_write_event_v1(execution_id,targets)
FROM public.etfiq_concurrency_input;
COMMIT;
SQL
b=$!

overlap=0
for attempt in $(seq 1 50); do
    if test "$(psql_ci -c "
        SELECT count(*) FROM pg_stat_activity
        WHERE application_name='p02_etfiq_writer_b'
            AND wait_event_type='Lock' AND wait_event='advisory'
            AND EXISTS (SELECT 1 FROM pg_stat_activity
                WHERE application_name='p02_etfiq_writer_a' AND wait_event='PgSleep')
    ")" = 1; then
        overlap=1
        break
    fi
    sleep 0.1
done
wait "$a"
wait "$b"
test "$overlap" = 1

python3 - "$mode" "$tmp/a.json" "$tmp/b.json" <<'PY'
import json
import pathlib
import sys

mode, a_path, b_path = sys.argv[1:]
def result(path):
    rows = [line for line in pathlib.Path(path).read_text().splitlines() if line.startswith("{")]
    assert len(rows) == 1
    return json.loads(rows[0])

a, b = result(a_path), result(b_path)
assert a["status"] == "RECORDED" and a["inserted"] == 3
if mode == "commit":
    assert b["status"] == "ALREADY_RECORDED" and b["inserted"] == 0
else:
    assert b["status"] == "RECORDED" and b["inserted"] == 3
PY
test "$(psql_ci -c "
    SELECT (SELECT count(*) FROM public.market_observations)=3
       AND (SELECT count(*) FROM public.decision_radar_ingestion_receipts)=3
       AND (SELECT count(*) FROM public.decision_radar_occurrence_queue_v1(clock_timestamp())
            WHERE status='RESOLVED')=3
       AND NOT EXISTS (SELECT 1 FROM public.market_observations
            GROUP BY indicator_code,observation_date,source_provider,revision_number HAVING count(*)>1)
")" = t
echo "PASS: observed overlapping sessions, serialized writer, $mode recovery, exact counts"
