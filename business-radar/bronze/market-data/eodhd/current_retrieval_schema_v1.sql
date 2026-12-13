-- Proposed source-local EOD response event; no second copy of captured bytes.
CREATE TABLE investment_os_internal.br_eodhd_current_retrieval_v1 (
    execution_id uuid PRIMARY KEY REFERENCES investment_os_internal.br_control_execution_v1(execution_id),
    capture_id uuid NOT NULL REFERENCES investment_os_internal.br_bronze_capture_v1(capture_id),
    provider_symbol text NOT NULL CHECK (provider_symbol ~ '^[A-Z0-9]+[.](LSE|WAR)$'),
    window_start date NOT NULL,
    window_end date NOT NULL,
    retrieved_at timestamptz NOT NULL,
    body_sha256 text NOT NULL CHECK (body_sha256 ~ '^[a-f0-9]{64}$'),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK (window_end-window_start=364),
    CHECK (window_end=(retrieved_at AT TIME ZONE 'UTC')::date-1),
    CHECK (retrieved_at<=recorded_at)
);
ALTER TABLE investment_os_internal.br_eodhd_current_retrieval_v1 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE investment_os_internal.br_eodhd_current_retrieval_v1
    FROM PUBLIC, anon, authenticated, service_role;
