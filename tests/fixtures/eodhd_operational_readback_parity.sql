-- Offline SQL template: replace the two exact comment markers with
-- CREATE TEMP TABLE <marker name> ON COMMIT DROP AS <committed monitor SQL>.
-- Use isolated schema mapping; never run unmodified against production.
CREATE SCHEMA investment_os_internal;
CREATE SCHEMA radar_runtime;
CREATE TABLE investment_os_internal.eodhd_series_gate(
    provider_symbol text,indicator_code text,instrument_id uuid,currency text,
    candidate_id bigint,status text,evidence jsonb
);
CREATE TABLE public.market_source_candidates(
    candidate_id bigint,indicator_code text,automation_status text,access_cost_pln numeric
);
CREATE TABLE public.market_indicators(indicator_code text,is_enabled boolean);
CREATE TABLE radar_runtime.eodhd_etf_refresh_log_v1(status text,dispatched_at timestamptz,finished_at timestamptz);
CREATE TABLE investment_os_internal.mock_pairs(symbol text,status text,price_date jsonb,dates date[]);
CREATE TABLE investment_os_internal.mock_calendar(symbol text,days date[]);
INSERT INTO investment_os_internal.mock_pairs
SELECT s,CASE WHEN s LIKE '%.LSE' THEN 'QUALIFIED_AT_READER_TARGET'
    ELSE 'QUALIFIED_DATED_REFRESH_DUE' END,
    to_jsonb(CASE WHEN s LIKE '%.LSE' THEN DATE '2026-12-11' ELSE DATE '2026-12-09' END),
    ARRAY(SELECT DATE '2025-12-11'+n FROM generate_series(1,250) n)
FROM unnest(ARRAY['EIMI.LSE','IUIT.LSE','IWDA.LSE','SMH.LSE','WSML.LSE','XDWT.LSE','CLD.WAR','DIG.WAR']) s;
INSERT INTO investment_os_internal.mock_calendar SELECT symbol,ARRAY[DATE '2026-12-11']
FROM investment_os_internal.mock_pairs;
INSERT INTO investment_os_internal.eodhd_series_gate
SELECT s.symbol,c.code,s.instrument_id,CASE WHEN s.symbol LIKE '%.LSE' THEN 'USD' ELSE 'PLN' END,
    c.candidate_id,'APPROVED','{"production_approved":true}'::jsonb
FROM (SELECT symbol,gen_random_uuid() instrument_id FROM investment_os_internal.mock_pairs) s
CROSS JOIN LATERAL (VALUES
    (CASE WHEN s.symbol LIKE '%.LSE' THEN 'DR_SCOPE_ETF_DAILY_CLOSE_RAW' ELSE 'DR_SCOPE_PL_PRICE_CLOSE_RAW' END,1),
    (CASE WHEN s.symbol LIKE '%.LSE' THEN 'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED' ELSE 'DR_SCOPE_PL_PRICE_CLOSE_ADJ' END,2)
) c(code,candidate_id);
INSERT INTO public.market_source_candidates
SELECT DISTINCT candidate_id,indicator_code,'APPROVED',0 FROM investment_os_internal.eodhd_series_gate;
INSERT INTO public.market_indicators
SELECT DISTINCT indicator_code,true FROM investment_os_internal.eodhd_series_gate;
CREATE FUNCTION investment_os_internal.br_silver_eodhd_approved_pair_v1(p timestamptz)
RETURNS TABLE(symbol text,status text,price_date jsonb,dates date[]) LANGUAGE sql STABLE SET search_path=''
AS $$ SELECT symbol,status,price_date,dates FROM investment_os_internal.mock_pairs $$;
CREATE FUNCTION investment_os_internal.eodhd_expected_sessions_v1(s text,f date,t date) RETURNS date[]
LANGUAGE sql STABLE SET search_path='' AS $$
    SELECT days FROM investment_os_internal.mock_calendar WHERE symbol=s
$$;
CREATE FUNCTION public.decision_radar_eodhd_quota_status_v1() RETURNS jsonb
LANGUAGE sql STABLE SET search_path='' AS $$
    SELECT '{"cap":20,"remaining":20,"reserved_calls":0,"account_quota_verified":false}'::jsonb
$$;
CREATE FUNCTION radar_runtime.eodhd_gpw_refresh_plan_v1() RETURNS jsonb
LANGUAGE sql STABLE SET search_path='' AS $$
    SELECT '{"status":"CANDIDATE_PLAN_READY","dispatch_enabled":false,"proposed_max_watchlist_calls":4}'::jsonb
$$;
-- P01_MONITOR_BASELINE
UPDATE investment_os_internal.eodhd_series_gate SET status='NEEDS_VALIDATION' WHERE provider_symbol='IUIT.LSE';
DELETE FROM investment_os_internal.mock_pairs WHERE symbol='IWDA.LSE';
UPDATE investment_os_internal.mock_calendar SET days=NULL WHERE symbol='SMH.LSE';
INSERT INTO investment_os_internal.mock_pairs SELECT * FROM investment_os_internal.mock_pairs WHERE symbol='EIMI.LSE';
UPDATE investment_os_internal.eodhd_series_gate SET currency='PLN' WHERE provider_symbol='XDWT.LSE';
INSERT INTO radar_runtime.eodhd_etf_refresh_log_v1 VALUES('REQUESTED',statement_timestamp()-interval '11 minutes',NULL);
-- P01_MONITOR_DEGRADED
DO $test$
DECLARE
    b jsonb;
    d jsonb;
BEGIN
    SELECT monitoring INTO b FROM p01_monitor_baseline;
    SELECT monitoring INTO d FROM p01_monitor_degraded;
    IF b->>'current_pairs' IS DISTINCT FROM '6' OR b->>'due_pairs' IS DISTINCT FROM '2'
        OR b->>'held_pairs' IS DISTINCT FROM '0' OR jsonb_array_length(d->'symbols')<>8
        OR d->>'current_pairs' IS DISTINCT FROM '1' OR d->>'held_pairs' IS DISTINCT FROM '5'
        OR d->>'due_pairs' IS DISTINCT FROM '2' OR d->>'data_state' IS DISTINCT FROM 'HOLD'
        OR d#>>'{legacy_transport,state}' IS DISTINCT FROM 'HOLD'
        THEN RAISE EXCEPTION 'monitor scenario mismatch'; END IF;
    IF EXISTS (
        SELECT 1 FROM (VALUES
            ('IUIT.LSE','SOURCE_AUTHORITY_HOLD'),('IWDA.LSE','PAIR_QUALITY_HOLD'),
            ('SMH.LSE','CALENDAR_HOLD'),('EIMI.LSE','PAIR_IDENTITY_HOLD'),('XDWT.LSE','SOURCE_AUTHORITY_HOLD')
        ) e(symbol,status)
        LEFT JOIN LATERAL (SELECT a->>'data_state' actual FROM jsonb_array_elements(d->'symbols') a
            WHERE a->>'symbol'=e.symbol) x ON true
        WHERE x.actual IS DISTINCT FROM e.status
    ) THEN RAISE EXCEPTION 'individual hold mismatch'; END IF;
END;
$test$;
