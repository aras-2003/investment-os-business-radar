-- Synthetic disposable dependencies for readback verifier and later atomic wrapper.
CREATE SCHEMA IF NOT EXISTS investment_os_internal;
CREATE TABLE investment_os_internal.eodhd_series_gate(
    instrument_id uuid,provider_symbol text,indicator_code text,candidate_id bigint,
    currency text,status text,evidence jsonb
);
CREATE TABLE public.market_source_candidates(candidate_id bigint,indicator_code text,automation_status text);
CREATE TABLE public.market_indicators(indicator_code text,is_enabled boolean);
CREATE TABLE investment_os_internal.eodhd_verify_fixture(
    code text PRIMARY KEY, payload jsonb
);
INSERT INTO public.market_source_candidates VALUES
    (1,'DR_SCOPE_ETF_DAILY_CLOSE_RAW','APPROVED'),(2,'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED','APPROVED');
INSERT INTO public.market_indicators SELECT indicator_code,true FROM public.market_source_candidates;
INSERT INTO investment_os_internal.eodhd_series_gate
SELECT '00000000-0000-0000-0000-000000000001','SYNTH.LSE',indicator_code,candidate_id,'USD',
    'APPROVED','{"production_approved":true}' FROM public.market_source_candidates;
INSERT INTO investment_os_internal.eodhd_verify_fixture
SELECT c.indicator_code,jsonb_build_object('status','QUALIFIED_VINTAGE','symbol','SYNTH.LSE',
    'indicator_code',c.indicator_code,'currency','USD','revision',1,'window_start','2025-01-01',
    'window_end','2025-12-31','session_count',200,'retrieved_at','2026-01-01T08:00:00+00:00',
    'recorded_at','2026-01-01T08:01:00+00:00','rows',r.rows,
    'sha256',encode(sha256(convert_to(r.rows::text,'UTF8')),'hex'))
FROM public.market_source_candidates c CROSS JOIN LATERAL (
    SELECT jsonb_agg(jsonb_build_object('date',DATE '2025-01-01'+i,
        'value',CASE WHEN c.candidate_id=1 THEN 11 ELSE 10 END) ORDER BY i) rows
    FROM generate_series(0,199) i
) r;
CREATE FUNCTION public.decision_radar_eodhd_read_vintage_v1(p_symbol text,p_indicator text,p_as_of timestamptz)
RETURNS jsonb LANGUAGE sql STABLE SET search_path=''
AS $fixture$
    SELECT payload FROM investment_os_internal.eodhd_verify_fixture
    WHERE code=p_indicator AND payload->>'symbol'=p_symbol -- Deliberately return malformed or out-of-cut payloads to exercise verifier fail-closed checks.
$fixture$;
