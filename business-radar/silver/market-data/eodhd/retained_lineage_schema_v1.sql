-- Proposed source-local historical binding. Admission and shared Bronze profile pending.
CREATE TABLE investment_os_internal.br_eodhd_retained_lineage_v1 (
    instrument_id uuid NOT NULL,
    provider_symbol text NOT NULL,
    indicator_code text NOT NULL,
    revision_number integer NOT NULL,
    request_id bigint NOT NULL REFERENCES investment_os_internal.eodhd_bonus_backfill_v1(request_id),
    capture_id uuid NOT NULL REFERENCES investment_os_internal.br_bronze_capture_v1(capture_id),
    body_sha256 text NOT NULL CHECK (body_sha256 ~ '^[0-9a-f]{64}$'),
    receipt_sha256 text NOT NULL CHECK (receipt_sha256 ~ '^[0-9a-f]{64}$'),
    original_available_at timestamptz NOT NULL,
    bound_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (instrument_id, provider_symbol, indicator_code, revision_number),
    UNIQUE (request_id, indicator_code),
    FOREIGN KEY (instrument_id, provider_symbol, indicator_code, revision_number)
        REFERENCES investment_os_internal.eodhd_vintage_receipts(
            instrument_id, provider_symbol, indicator_code, revision_number
        ),
    CHECK (original_available_at <= bound_at),
    CHECK (indicator_code IN (
        'DR_SCOPE_ETF_DAILY_CLOSE_RAW','DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED',
        'DR_SCOPE_PL_PRICE_CLOSE_RAW','DR_SCOPE_PL_PRICE_CLOSE_ADJ'
    ))
);
ALTER TABLE investment_os_internal.br_eodhd_retained_lineage_v1 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE investment_os_internal.br_eodhd_retained_lineage_v1
    FROM PUBLIC, anon, authenticated, service_role;
