-- Synthetic dependencies only; execute in a disposable, dedicated database.
CREATE SCHEMA IF NOT EXISTS investment_os_internal;
CREATE TABLE investment_os_internal.eodhd_series_gate (
    instrument_id uuid, provider_symbol text, indicator_code text,
    candidate_id bigint, currency text, status text, evidence jsonb
);
CREATE TABLE investment_os_internal.eodhd_bonus_backfill_v1 (
    request_id bigint, symbol text, from_date date, to_date date,
    claimed_at timestamptz, provider_status int, retrieved_at timestamptz,
    payload_text text, payload_sha256 text, captured_rows int
);
CREATE TABLE investment_os_internal.eodhd_vintage_receipts (
    instrument_id uuid, provider_symbol text, indicator_code text,
    revision_number int, window_start date, window_end date, session_count int,
    content_sha256 text, retrieved_at timestamptz, recorded_at timestamptz
);
CREATE TABLE public.market_source_candidates (
    candidate_id bigint, indicator_code text, automation_status text
);
CREATE TABLE public.market_indicators (indicator_code text, is_enabled boolean);
CREATE TABLE public.instruments (instrument_id uuid, currency text);
CREATE TABLE investment_os_internal.eodhd_test_vintages (
    symbol text, indicator text, payload jsonb
);
INSERT INTO public.instruments VALUES ('00000000-0000-0000-0000-000000000001', 'USD');
INSERT INTO public.market_source_candidates VALUES
    (1, 'DR_SCOPE_ETF_DAILY_CLOSE_RAW', 'APPROVED'),
    (2, 'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED', 'APPROVED');
INSERT INTO public.market_indicators
SELECT indicator_code, true FROM public.market_source_candidates;
INSERT INTO investment_os_internal.eodhd_series_gate
SELECT '00000000-0000-0000-0000-000000000001', 'SYNTH.LSE', indicator_code,
    candidate_id, 'USD', 'APPROVED', '{"production_approved":true}'
FROM public.market_source_candidates;
INSERT INTO investment_os_internal.eodhd_bonus_backfill_v1
SELECT 1, 'SYNTH.LSE', DATE '2026-01-05', DATE '2026-01-05',
    TIMESTAMPTZ '2026-01-06 07:00+00', 200, TIMESTAMPTZ '2026-01-06 08:00+00',
    body, encode(sha256(convert_to(body, 'UTF8')), 'hex'), 1
FROM (VALUES (
    '[{"date":"2026-01-05","open":10,"high":12,"low":9,"close":11,"adjusted_close":10,"volume":100}]'
)) AS s(body);
INSERT INTO investment_os_internal.eodhd_test_vintages
SELECT 'SYNTH.LSE', indicator_code, jsonb_build_object(
    'status', 'QUALIFIED_VINTAGE', 'symbol', 'SYNTH.LSE', 'currency', 'USD',
    'indicator_code', indicator_code, 'retrieved_at', '2026-01-06T08:00:00+00:00',
    'recorded_at', '2026-01-06T09:00:00+00:00', 'revision', 1,
    'window_start', '2026-01-05', 'window_end', '2026-01-05', 'last_session', '2026-01-05',
    'session_count', 1, 'rows', rows, 'sha256', encode(sha256(convert_to(rows::text, 'UTF8')), 'hex')
)
FROM public.market_source_candidates c
CROSS JOIN LATERAL (
    SELECT jsonb_build_array(jsonb_build_object(
        'date', '2026-01-05', 'value', CASE WHEN c.candidate_id = 1 THEN 11 ELSE 10 END
    )) AS rows
) p;
INSERT INTO investment_os_internal.eodhd_vintage_receipts
SELECT '00000000-0000-0000-0000-000000000001', symbol, indicator,
    1, DATE '2026-01-05', DATE '2026-01-05', 1, payload->>'sha256',
    TIMESTAMPTZ '2026-01-06 08:00+00', TIMESTAMPTZ '2026-01-06 09:00+00'
FROM investment_os_internal.eodhd_test_vintages;
-- Test doubles for legacy dependencies; no provider transport or real capture.
CREATE FUNCTION investment_os_internal.br_silver_eodhd_retained_windows_v1(
    p_as_of timestamptz, p_symbols text[]
)
RETURNS TABLE (
    symbol text, request_id bigint, expected date[], math_ready boolean, hash_ok boolean, shape_ok boolean
)
LANGUAGE sql STABLE SET search_path = ''
AS $fixture$
    SELECT b.symbol, b.request_id, ARRAY[DATE '2026-01-05'], true,
        encode(sha256(convert_to(b.payload_text, 'UTF8')), 'hex') = b.payload_sha256, true
    FROM investment_os_internal.eodhd_bonus_backfill_v1 b
    -- Fixed fixture horizon, never the database wall clock.
    WHERE b.symbol = ANY(p_symbols) AND b.retrieved_at <= p_as_of
        AND p_as_of <= TIMESTAMPTZ '2026-01-06 10:00+00'
$fixture$;
CREATE FUNCTION public.decision_radar_eodhd_read_vintage_v1(
    p_symbol text, p_indicator text, p_as_of timestamptz
)
RETURNS jsonb
LANGUAGE sql STABLE SET search_path = ''
AS $fixture$
    SELECT v.payload FROM investment_os_internal.eodhd_test_vintages v
    WHERE v.symbol = p_symbol AND v.indicator = p_indicator
        AND (v.payload->>'recorded_at')::timestamptz <= p_as_of
$fixture$;
