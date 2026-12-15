-- Synthetic disposable database only. No private configuration or provider traffic.
CREATE SCHEMA investment_os_internal;
CREATE SCHEMA vault;
CREATE TABLE vault.decrypted_secrets(name text,decrypted_secret text);
CREATE TABLE investment_os_internal.eodhd_series_gate(
    instrument_id uuid,provider_symbol text,indicator_code text,candidate_id bigint,
    currency text,status text,evidence jsonb
);
CREATE TABLE public.market_source_candidates(
    candidate_id bigint,indicator_code text,automation_status text,access_cost_pln numeric
);
CREATE TABLE public.market_indicators(indicator_code text,is_enabled boolean);
CREATE TABLE public.p01_route_fixture(
    process_id text,ticker text,symbol text,currency text,ordinal int
);
INSERT INTO public.p01_route_fixture VALUES
    ('B.EODHD.IUIT.001','IUIT','IUIT.LSE','USD',1),
    ('B.EODHD.EMIM.001','EMIM','EIMI.LSE','USD',2),
    ('B.EODHD.SWDA.001','SWDA','IWDA.LSE','USD',3),
    ('B.EODHD.SMH.001','SMH','SMH.LSE','USD',4),
    ('B.EODHD.WSML.001','WSML','WSML.LSE','USD',5),
    ('B.EODHD.XDWT.001','XDWT','XDWT.LSE','USD',6),
    ('B.EODHD.CLD.001','CLD','CLD.WAR','PLN',7),
    ('B.EODHD.DIG.001','DIG','DIG.WAR','PLN',8);
CREATE TABLE public.p01_plan_fixture(symbol text PRIMARY KEY, payload jsonb);
INSERT INTO public.market_indicators VALUES
    ('DR_SCOPE_ETF_DAILY_CLOSE_RAW',true),('DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED',true),
    ('DR_SCOPE_PL_PRICE_CLOSE_RAW',true),('DR_SCOPE_PL_PRICE_CLOSE_ADJ',true);
INSERT INTO investment_os_internal.eodhd_series_gate
SELECT lpad(f.ordinal::text,32,'0')::uuid,f.symbol,i.indicator_code,
    f.ordinal*10+row_number() OVER (PARTITION BY f.ordinal ORDER BY i.indicator_code),
    f.currency,'APPROVED','{"production_approved":true}'::jsonb
FROM public.p01_route_fixture f CROSS JOIN public.market_indicators i
WHERE (f.currency='USD' AND i.indicator_code LIKE 'DR_SCOPE_ETF_%')
    OR (f.currency='PLN' AND i.indicator_code LIKE 'DR_SCOPE_PL_%');
INSERT INTO public.market_source_candidates
SELECT candidate_id,indicator_code,'APPROVED',0
FROM investment_os_internal.eodhd_series_gate;
INSERT INTO public.p01_plan_fixture
SELECT provider_symbol,jsonb_build_object('status','READY_FOR_CAPTURE',
    'eligible_series',jsonb_agg(indicator_code ORDER BY indicator_code))
FROM investment_os_internal.eodhd_series_gate GROUP BY provider_symbol;
CREATE FUNCTION public.decision_radar_eodhd_ingestion_plan_v1(p_symbol text)
RETURNS jsonb LANGUAGE sql STABLE SET search_path=''
AS $$ SELECT payload FROM public.p01_plan_fixture WHERE symbol=p_symbol $$;
INSERT INTO vault.decrypted_secrets
SELECT 'br_control_eodhd_route_'||lower(ticker)||'_v1',
    jsonb_build_object('process_id',process_id,'ticker',ticker,'symbol',symbol,'currency',currency,
        'source_profile','EODHD_CURRENT_EOD_V1','receipt_contract','BR_EODHD_CLAIMED_RECEIPT_V1',
        'approved',true,'raw_retention_approved',true,'retention_evidence','SYNTHETIC_TEST_ONLY')::text
FROM public.p01_route_fixture;
