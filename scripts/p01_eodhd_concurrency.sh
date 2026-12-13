#!/usr/bin/env bash
# Disposable local PostgreSQL only. No external provider, scheduler or production credentials.
set -euo pipefail
[[ ${PGHOST:-} == 127.0.0.1 && ${PGDATABASE:-} == br_p01_concurrency_test ]]
[[ ${PGPORT:-5432} =~ ^[0-9]+$ ]]
unset PGHOSTADDR PGSERVICE PGSERVICEFILE
: "${BR_EODHD_LEGACY_SQL:?reviewed private dependency SQL required}"
: "${BR_EODHD_LEGACY_SHA256:?independently reviewed dependency SHA-256 required}"
: "${BR_SHARED_EVENT_LINK_SQL:?reviewed shared event linker dependency required}"
linker=$(realpath "$BR_SHARED_EVENT_LINK_SQL")
printf '%s  %s\n' ba0918a0098b199bf5f5db6de6ee20a09e08a62413f9631247894c70168db703 "$linker" | sha256sum --check --status
[[ "$BR_EODHD_LEGACY_SHA256" =~ ^[a-f0-9]{64}$ ]]
legacy=$(realpath "$BR_EODHD_LEGACY_SQL")
printf '%s  %s\n' "$BR_EODHD_LEGACY_SHA256" "$legacy" | sha256sum --check --status
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
export PGOPTIONS='-c statement_timeout=25000 -c lock_timeout=15000'
ps=(psql -X -w -qAt -v ON_ERROR_STOP=1 -h 127.0.0.1 -p "${PGPORT:-5432}" -d "$PGDATABASE")
[[ $("${ps[@]}" -c "SELECT current_database()='br_p01_concurrency_test'
  AND NOT pg_is_in_recovery() AND to_regnamespace('investment_os_internal') IS NULL
  AND NOT EXISTS(SELECT 1 FROM pg_tables WHERE schemaname='public')
  AND (SELECT count(*) FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role'))=3") == t ]]
cd "$root"
"${ps[@]}" -1 \
  -f tests/fixtures/eodhd_publish_current_storage.sql \
  -f tests/fixtures/eodhd_publish_event_dependencies.sql \
  -f "$legacy" \
  -f business-radar/silver/market-data/eodhd/decode_close_v1.sql \
  -f business-radar/control-plane/audit/retrieval_event_schema_v1.sql \
  -f "$linker" \
  -f business-radar/bronze/market-data/eodhd/record_retrieval_v1.sql \
  -f business-radar/silver/market-data/eodhd/prepare_event_v1.sql \
  -f business-radar/silver/market-data/eodhd/verify_current_v1.sql \
  -f business-radar/silver/market-data/eodhd/current_event_result_schema_v1.sql \
  -f business-radar/silver/market-data/eodhd/publish_event_v1.sql \
  -f tests/fixtures/eodhd_concurrency_seed.sql

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
invoke() {
  printf "%s %s %d;" \
    "SELECT investment_os_internal.br_silver_eodhd_publish_event_v1(execution_id,selected)->>'status'" \
    "FROM investment_os_internal.p01_case_input WHERE case_no=" "$1"
}
await_true() {
  local sql=$1
  for _ in {1..50}; do
    if [[ $("${ps[@]}" -c "$sql") == t ]]; then return 0; fi
    sleep 0.1
  done
  return 1
}
race() {
  local first=$1 second=$2 expected_a=$3 expected_b=$4 pid_a pid_b
  PGAPPNAME=p01_race_a "${ps[@]}" -c "BEGIN; $(invoke "$first") SELECT pg_sleep(8); COMMIT;" >"$tmp/a" &
  pid_a=$!
  await_true "SELECT count(*)>=3 FROM pg_locks l JOIN pg_stat_activity a USING(pid)
    WHERE a.application_name='p01_race_a' AND l.locktype='advisory' AND l.granted"
  PGAPPNAME=p01_race_b "${ps[@]}" -c "$(invoke "$second")" >"$tmp/b" &
  pid_b=$!
  await_true "SELECT EXISTS(SELECT 1 FROM pg_stat_activity b JOIN pg_stat_activity a
    ON a.pid=ANY(pg_blocking_pids(b.pid)) WHERE b.application_name='p01_race_b'
    AND a.application_name='p01_race_a' AND b.wait_event_type='Lock' AND b.wait_event='advisory')"
  wait "$pid_a"; wait "$pid_b"
  grep -qx "$expected_a" "$tmp/a"; grep -qx "$expected_b" "$tmp/b"
  printf 'PASS: observed advisory lock wait, %s / %s\n' "$expected_a" "$expected_b"
}
race 1 1 VERIFIED_WRITTEN ALREADY_RECORDED
race 2 3 VERIFIED_NO_CHANGE VERIFIED_NO_CHANGE
"${ps[@]}" -c "BEGIN; $(invoke 4) ROLLBACK;" | grep -qx VERIFIED_NO_CHANGE
[[ $("${ps[@]}" -c "SELECT NOT EXISTS(SELECT 1 FROM investment_os_internal.br_eodhd_current_result_v1 r
  JOIN investment_os_internal.p01_case_input i USING(execution_id) WHERE i.case_no=4)") == t ]]
[[ $("${ps[@]}" -c "$(invoke 4)") == VERIFIED_NO_CHANGE ]]
[[ $("${ps[@]}" -c "SELECT
  (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)=1
  AND (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)=4
  AND (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1)=4
  AND (SELECT count(*) FROM investment_os_internal.eodhd_vintage_receipts)=2
  AND (SELECT count(*) FROM public.decision_radar_ingestion_receipts)=2
  AND (SELECT count(*) FROM public.decision_radar_scoped_raw_facts)=
      (SELECT sum(session_count) FROM investment_os_internal.eodhd_vintage_receipts)
  AND (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1 WHERE status='VERIFIED_WRITTEN')=1
  AND (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1
       WHERE status='VERIFIED_NO_CHANGE')=3") == t ]]
echo 'PASS: concurrent publication, rollback/retry and final cardinality; dispose local database'
