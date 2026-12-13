-- Dependency fixture for writer only. Disposable database, synthetic 200-session window.
CREATE SCHEMA IF NOT EXISTS investment_os_internal;
CREATE TABLE investment_os_internal.eodhd_bonus_backfill_v1(
    request_id bigint PRIMARY KEY,symbol text,from_date date,to_date date,provider_status int,
    retrieved_at timestamptz,payload_text text,payload_sha256 text,captured_rows int
);
CREATE TABLE investment_os_internal.br_bronze_capture_v1(
    capture_id uuid PRIMARY KEY,source_profile text,source_url text,retrieved_at timestamptz,
    recorded_at timestamptz,media_type text,parser_version text,body bytea,body_sha256 text
);
CREATE TABLE investment_os_internal.eodhd_vintage_receipts(
    instrument_id uuid,provider_symbol text,indicator_code text,revision_number int,
    PRIMARY KEY(instrument_id,provider_symbol,indicator_code,revision_number)
);
CREATE TABLE investment_os_internal.eodhd_binding_test_switch(allowed boolean, count_sessions integer);
INSERT INTO investment_os_internal.eodhd_binding_test_switch VALUES(true,200);
INSERT INTO investment_os_internal.eodhd_bonus_backfill_v1
SELECT 1,'SYNTH.LSE',DATE '2025-01-01',DATE '2025-12-31',200,TIMESTAMPTZ '2026-01-01 08:00+00',
    'synthetic original',encode(sha256(convert_to('synthetic original','UTF8')),'hex'),200;
INSERT INTO investment_os_internal.br_bronze_capture_v1
SELECT '00000000-0000-0000-0000-000000000001','EODHD_RETAINED_EOD_V1',
    'https://eodhd.com/api/eod/SYNTH.LSE?from=2025-01-01&to=2025-12-31&period=d&fmt=json',
    retrieved_at,TIMESTAMPTZ '2026-01-02 08:00+00','application/json','1.0.0',
    convert_to(payload_text,'UTF8'),payload_sha256
FROM investment_os_internal.eodhd_bonus_backfill_v1;
INSERT INTO investment_os_internal.eodhd_vintage_receipts VALUES
    ('00000000-0000-0000-0000-000000000010','SYNTH.LSE','DR_SCOPE_ETF_DAILY_CLOSE_RAW',1),
    ('00000000-0000-0000-0000-000000000010','SYNTH.LSE','DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED',2);
-- Test double for an already qualified reader; no real EODHD data or authority.
CREATE FUNCTION investment_os_internal.br_silver_eodhd_retained_pair_reader_v1(
    p_as_of timestamptz,p_symbols text[]
)
RETURNS TABLE(
    request_id bigint,body_sha256 text,instrument_id uuid,provider_symbol text,currency text,
    session_date date,raw_close numeric,adjusted_close numeric,raw_sha256 text,adjusted_sha256 text,
    raw_revision int,adjusted_revision int,retrieved_at timestamptz,available_at timestamptz
)
LANGUAGE sql STABLE SET search_path=''
AS $fixture$
    SELECT b.request_id,b.payload_sha256,'00000000-0000-0000-0000-000000000010'::uuid,
        b.symbol,'USD',b.from_date+g.i,11::numeric,10::numeric,repeat('a',64),repeat('b',64),
        1,2,b.retrieved_at,TIMESTAMPTZ '2026-01-01 09:00+00'
    FROM investment_os_internal.eodhd_bonus_backfill_v1 b
    CROSS JOIN investment_os_internal.eodhd_binding_test_switch s
    CROSS JOIN LATERAL generate_series(0,s.count_sessions-1) g(i)
    WHERE s.allowed AND b.symbol=ANY(p_symbols) AND p_as_of>=TIMESTAMPTZ '2026-01-01 09:00+00'
$fixture$;
