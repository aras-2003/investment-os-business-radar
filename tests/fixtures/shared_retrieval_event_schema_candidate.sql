-- Proposed common retrieval event contract; TEST fixture, not an admitted migration.
-- One control execution/request per source response. Source-specific finalizer
-- proves actual transport, exact process/URL, rights and dispatch scope first.
CREATE TABLE investment_os_internal.br_bronze_retrieval_event_v1 (
    execution_id uuid PRIMARY KEY
        REFERENCES investment_os_internal.br_control_execution_v1(execution_id),
    control_request_id bigint NOT NULL UNIQUE CHECK (control_request_id > 0),
    capture_id uuid NOT NULL
        REFERENCES investment_os_internal.br_bronze_capture_v1(capture_id),
    response_sha256 text NOT NULL CHECK (response_sha256 ~ '^[a-f0-9]{64}$'),
    response_hash_basis text NOT NULL CHECK (
        response_hash_basis IN ('ORIGINAL_HTTP_BYTES','DECODED_HTTP_TEXT_UTF8')
    ),
    retrieved_at timestamptz NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK (isfinite(retrieved_at) AND isfinite(recorded_at) AND retrieved_at <= recorded_at)
);
ALTER TABLE investment_os_internal.br_bronze_retrieval_event_v1 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE investment_os_internal.br_bronze_retrieval_event_v1
    FROM PUBLIC, anon, authenticated, service_role;
