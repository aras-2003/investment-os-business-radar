#!/usr/bin/env bash
# G3 trusted concurrency: disposable local PostgreSQL only; no live source calls.
set -euo pipefail
[[ ${PGHOST:-} == 127.0.0.1 && ${PGDATABASE:-} == br_p01_concurrency_test ]]
[[ ${PGPORT:-5432} =~ ^[0-9]+$ ]]
unset PGHOSTADDR PGSERVICE PGSERVICEFILE
export PGOPTIONS='-c statement_timeout=25000 -c lock_timeout=15000'
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
ps=(psql -X -w -qAt -v ON_ERROR_STOP=1 -h 127.0.0.1 -p "${PGPORT:-5432}" -d "$PGDATABASE")
# Setup is the separately reviewed G3 fixture baseline, not a production dump.
# Fail closed on nonempty or non-synthetic dependency relations.
[[ $("${ps[@]}" -c "SELECT current_database()='br_p01_concurrency_test'
    AND NOT pg_is_in_recovery()
    AND (SELECT count(*) FROM vault.decrypted_secrets)=1
    AND EXISTS(SELECT 1 FROM vault.decrypted_secrets
        WHERE name='br_control_eodhd_route_iuit_v1'
        AND decrypted_secret::jsonb->>'retention_evidence'='SYNTHETIC_TEST_ONLY')
    AND (SELECT count(*) FROM net._http_response)=0
    AND (SELECT count(*) FROM investment_os_internal.br_control_execution_v1)=0
    AND (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)=0
    AND (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)=0
    AND (SELECT count(*) FROM investment_os_internal.eodhd_quota_daily)=0
    AND (SELECT count(*) FROM investment_os_internal.eodhd_capture_transport_tickets_v1)=0
    AND (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1)=0
    AND (SELECT count(*) FROM investment_os_internal.eodhd_vintage_receipts)=0
    AND (SELECT count(*) FROM public.decision_radar_scoped_raw_facts)=0
    AND (SELECT count(*) FROM public.decision_radar_ingestion_receipts)=0
    AND to_regclass('investment_os_internal.p01_case_input') IS NULL") == t ]]
"${ps[@]}" -1 -f "$root/tests/fixtures/eodhd_concurrency_seed.sql"
tmp=$(mktemp -d)
pid_a= pid_b=
cleanup() {
  if [[ -n $pid_a ]]; then kill "$pid_a" 2>/dev/null || true; wait "$pid_a" 2>/dev/null || true; fi
  if [[ -n $pid_b ]]; then kill "$pid_b" 2>/dev/null || true; wait "$pid_b" 2>/dev/null || true; fi
  rm -rf "$tmp"
}
trap cleanup EXIT
invoke() {
  local mode=$1 case_no=$2 expr
  case "$mode" in
    bronze) expr="investment_os_internal.br_eodhd_finalize_receipt_v1(execution_id)" ;;
    silver) expr="investment_os_internal.br_silver_eodhd_publish_event_v1(execution_id,selected)" ;;
    *) return 1 ;;
  esac
  printf "SELECT %s->>'status' FROM investment_os_internal.p01_case_input WHERE case_no=%d;" "$expr" "$case_no"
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
  local mode=$1 first=$2 second=$3 disposition=$4 expected_a=$5 expected_b=$6
  local app_a=p01_race_a_$$ app_b=p01_race_b_$$
  [[ $disposition == COMMIT || $disposition == ROLLBACK ]]
  PGAPPNAME=$app_a "${ps[@]}" -c "BEGIN; $(invoke "$mode" "$first") SELECT pg_sleep(8); $disposition;" >"$tmp/a" &
  pid_a=$!
  await_true "SELECT EXISTS(SELECT 1 FROM pg_stat_activity
    WHERE application_name='$app_a' AND wait_event='PgSleep')"
  PGAPPNAME=$app_b "${ps[@]}" -c "$(invoke "$mode" "$second")" >"$tmp/b" &
  pid_b=$!
  await_true "SELECT EXISTS(SELECT 1 FROM pg_stat_activity b JOIN pg_stat_activity a
    ON a.pid=ANY(pg_blocking_pids(b.pid)) WHERE b.application_name='$app_b'
    AND a.application_name='$app_a' AND b.wait_event_type='Lock')"
  wait "$pid_a"; pid_a=
  wait "$pid_b"; pid_b=
  grep -Fxq "$expected_a" "$tmp/a"; grep -Fxq "$expected_b" "$tmp/b"
  printf 'PASS: %s %s observed lock wait, %s / %s\n' "$mode" "$disposition" "$expected_a" "$expected_b"
}
# Different executions first: race for the same original content digest.
race bronze 1 2 COMMIT SUCCEEDED SUCCEEDED
race bronze 3 3 COMMIT SUCCEEDED ALREADY_RECORDED
race bronze 4 4 ROLLBACK SUCCEEDED SUCCEEDED
[[ $("${ps[@]}" -c "SELECT
    (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)=1
    AND (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)=4
    AND (SELECT count(*) FROM investment_os_internal.br_control_execution_v1 WHERE state='SUCCEEDED')=4
    AND NOT EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 e
        JOIN investment_os_internal.br_control_execution_v1 x USING(execution_id)
        JOIN investment_os_internal.br_bronze_capture_v1 b ON b.capture_id=e.capture_id
        WHERE NOT (b.retrieved_at<=e.retrieved_at AND b.recorded_at<=e.recorded_at
            AND e.recorded_at<=x.finished_at))
    AND (SELECT sum(reserved_calls) FROM investment_os_internal.eodhd_quota_daily)=8") == t ]]
# Silver in separate statements after Bronze commits.
race silver 1 1 COMMIT VERIFIED_WRITTEN ALREADY_RECORDED
race silver 2 3 COMMIT VERIFIED_NO_CHANGE VERIFIED_NO_CHANGE
race silver 4 4 ROLLBACK VERIFIED_NO_CHANGE VERIFIED_NO_CHANGE
[[ $("${ps[@]}" -c "SELECT
    (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)=1
    AND (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)=4
    AND (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1)=4
    AND (SELECT count(*) FROM investment_os_internal.eodhd_vintage_receipts)=2
    AND (SELECT count(*) FROM public.decision_radar_ingestion_receipts)=2
    AND (SELECT count(*) FROM public.decision_radar_scoped_raw_facts)=
        (SELECT sum(session_count) FROM investment_os_internal.eodhd_vintage_receipts)
    AND NOT EXISTS(SELECT 1 FROM public.decision_radar_scoped_raw_facts WHERE observed_value<>11)
    AND (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1 WHERE status='VERIFIED_WRITTEN')=1
    AND (SELECT count(*) FROM investment_os_internal.br_eodhd_current_result_v1 WHERE status='VERIFIED_NO_CHANGE')=3
    AND (SELECT sum(reserved_calls) FROM investment_os_internal.eodhd_quota_daily)=8") == t ]]
echo 'PASS: trusted Bronze and Silver overlap, rollback/retry and cardinality; dispose local database'
