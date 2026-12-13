#!/usr/bin/env bash
# Standalone P02 test; no shared workflow edits and no network/production access.
# Requires the already available pinned image used by architecture CI.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
image=postgres:17.12-bookworm
name="p02-etfiq-local-$$"
db=p02_etfiq_concurrency
docker image inspect "$image" >/dev/null
docker run --detach --rm --pull=never --name "$name" --network none \
    --env POSTGRES_HOST_AUTH_METHOD=trust "$image" >/dev/null
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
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

load() {
    docker exec -i "$name" psql -X -q -v ON_ERROR_STOP=1 -U postgres -d "$db" --single-transaction
}

for mode in commit rollback; do
    docker exec "$name" createdb -U postgres "$db"
    {
        cat <<'SQL'
CREATE SCHEMA investment_os_internal;
CREATE SCHEMA radar_runtime;
CREATE TABLE investment_os_internal.br_bronze_capture_v1 (
    capture_id uuid PRIMARY KEY DEFAULT gen_random_uuid(), source_profile text NOT NULL,
    source_url text NOT NULL, retrieved_at timestamptz NOT NULL, recorded_at timestamptz NOT NULL,
    media_type text NOT NULL, parser_version text NOT NULL, body bytea NOT NULL,
    body_sha256 text GENERATED ALWAYS AS (encode(sha256(body),'hex')) STORED,
    UNIQUE(source_profile,body_sha256), CHECK(retrieved_at<=recorded_at)
);
CREATE TABLE investment_os_internal.br_control_execution_v1 (
    execution_id uuid PRIMARY KEY DEFAULT gen_random_uuid(), process_id text NOT NULL,
    slot_at timestamptz NOT NULL, request_id bigint UNIQUE NOT NULL, requested_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL, transport_kind text NOT NULL, response_role text NOT NULL,
    etfiq_dispatch_key text, etfiq_scope jsonb, state text NOT NULL DEFAULT 'REQUESTED',
    reason text, claimed_at timestamptz, finished_at timestamptz, result_ref uuid, UNIQUE(process_id,slot_at)
);
CREATE TABLE investment_os_internal.br_bronze_retrieval_event_v1 (
    execution_id uuid PRIMARY KEY REFERENCES investment_os_internal.br_control_execution_v1,
    control_request_id bigint UNIQUE NOT NULL,
    capture_id uuid NOT NULL REFERENCES investment_os_internal.br_bronze_capture_v1,
    response_sha256 text NOT NULL, response_hash_basis text NOT NULL,
    retrieved_at timestamptz NOT NULL, recorded_at timestamptz NOT NULL, CHECK(retrieved_at<=recorded_at)
);
CREATE TABLE radar_runtime.etfiq_fetch_log (
    run_key text PRIMARY KEY, mode text, status text, slot_at timestamptz UNIQUE,
    dispatched_at timestamptz, requests jsonb, due_ids bigint[], original_due_ids bigint[]
);
SQL
        # Promote existing TEMP-only synthetic dependencies into this isolated database.
        sed -e 's/CREATE TEMP TABLE/CREATE TABLE/g' -e 's/ON COMMIT DROP//g' \
            -e 's/pg_temp\.br_bronze_retrieval_event_v1/investment_os_internal.br_bronze_retrieval_event_v1/g' \
            -e 's/pg_temp\./public./g' tests/fixtures/etfiq_write_event_dependencies.sql
        printf '%s\n' \
            'DROP TRIGGER etfiq_test_bind_receipt ON public.decision_radar_ingestion_receipts;' \
            'DROP FUNCTION public.decision_radar_occurrence_queue_v1(timestamptz);'
        cat business-radar/bronze/etfiq/computed_capture_v1.sql \
            business-radar/silver/etfiq/project_v1.sql \
            business-radar/silver/etfiq/bind_capture_v1.sql \
            business-radar/bronze/etfiq/store_computed_v1.sql \
            business-radar/bronze/etfiq/read_computed_v1.sql \
            tests/fixtures/shared_retrieval_event_scoped_link_candidate.sql \
            tests/fixtures/etfiq_bind_event_missing_family_candidate.sql \
            business-radar/silver/etfiq/fact_matches_v1.sql \
            business-radar/silver/etfiq/receipt_notes_v1.sql \
            business-radar/silver/etfiq/verify_receipts_v1.sql \
            business-radar/silver/etfiq/write_event_v1.sql \
            tests/fixtures/etfiq_bind_page_receipt_candidate.sql \
            tests/fixtures/etfiq_concurrency_local_seed.sql
    } | load
    bash tests/fixtures/etfiq_concurrency_probe.sh "$name" "$mode"
    docker exec "$name" dropdb -U postgres "$db"
done
echo 'PASS: standalone source-local concurrency test (synthetic dependency contracts)'
