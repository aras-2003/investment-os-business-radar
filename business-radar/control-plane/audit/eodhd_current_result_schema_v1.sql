-- Private append-only result receipt by contract; data values remain in existing vintage storage.
CREATE TABLE investment_os_internal.br_eodhd_current_result_v1 (
    execution_id uuid PRIMARY KEY
        REFERENCES investment_os_internal.br_bronze_retrieval_event_v1(execution_id),
    instrument_id uuid NOT NULL,
    provider_symbol text NOT NULL,
    raw_code text NOT NULL,
    adjusted_code text NOT NULL,
    raw_revision integer NOT NULL CHECK (raw_revision > 0),
    adjusted_revision integer NOT NULL CHECK (adjusted_revision > 0),
    status text NOT NULL CHECK (status IN ('VERIFIED_WRITTEN','VERIFIED_NO_CHANGE')),
    session_count integer NOT NULL CHECK (session_count BETWEEN 200 AND 260),
    facts_written integer NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp() CHECK (isfinite(recorded_at)),
    FOREIGN KEY(instrument_id,provider_symbol,raw_code,raw_revision)
        REFERENCES investment_os_internal.eodhd_vintage_receipts(
            instrument_id,provider_symbol,indicator_code,revision_number),
    FOREIGN KEY(instrument_id,provider_symbol,adjusted_code,adjusted_revision)
        REFERENCES investment_os_internal.eodhd_vintage_receipts(
            instrument_id,provider_symbol,indicator_code,revision_number),
    CHECK ((status='VERIFIED_WRITTEN' AND facts_written=2*session_count)
        OR (status='VERIFIED_NO_CHANGE' AND facts_written=0)),
    CHECK ((provider_symbol LIKE '%.LSE' AND raw_code='DR_SCOPE_ETF_DAILY_CLOSE_RAW'
            AND adjusted_code='DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED')
        OR (provider_symbol LIKE '%.WAR' AND raw_code='DR_SCOPE_PL_PRICE_CLOSE_RAW'
            AND adjusted_code='DR_SCOPE_PL_PRICE_CLOSE_ADJ'))
);
ALTER TABLE investment_os_internal.br_eodhd_current_result_v1 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE investment_os_internal.br_eodhd_current_result_v1
    FROM PUBLIC, anon, authenticated, service_role;
