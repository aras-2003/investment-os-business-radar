-- Synthetic local database only. Never install on shared TEST or PROD.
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
    retrieved_at timestamptz NOT NULL, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK(retrieved_at<=recorded_at)
);
CREATE TABLE radar_runtime.etfiq_fetch_log (
    run_key text PRIMARY KEY, mode text, status text, slot_at timestamptz UNIQUE,
    dispatched_at timestamptz, requests jsonb, due_ids bigint[], original_due_ids bigint[],
    finished_at timestamptz, receipt_finalized_at timestamptz, page_results jsonb, detail text
);
CREATE SCHEMA net;
CREATE TABLE net._http_response (
    id bigint PRIMARY KEY, status_code int, timed_out boolean, error_msg text,
    created timestamptz, content text
);
CREATE TABLE radar_runtime.manual_ohlcv_failure_attempts (occurrence_id bigint, slot_at timestamptz);
CREATE TABLE public.decision_radar_global_runs (run_key text PRIMARY KEY);
