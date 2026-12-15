-- Disposable only; install exact shared v4 execution/v7 capture before this fixture.
-- Mock private vault and pg_net; no network or production credentials.
CREATE SCHEMA vault;
CREATE SCHEMA net;
CREATE TABLE vault.decrypted_secrets(name text,decrypted_secret text);
CREATE TABLE net._http_response(id bigint PRIMARY KEY,created timestamptz,status_code int,
    timed_out boolean,error_msg text,content text);
CREATE TABLE investment_os_internal.eodhd_capture_transport_tickets_v1(
    token_hash text PRIMARY KEY CHECK(token_hash ~ '^[0-9a-f]{64}$'),
    ticker text NOT NULL CHECK(ticker IN ('CLD','DIG','SWDA','SMH','IUIT','EMIM','VUSA','WSML','XDWT','XPL',
        'SPY','AAPL','ACN','DWS_XDWT','BKNG','WIG','CLD_REVIEW','DIG_REVIEW')),
    issued_at timestamptz NOT NULL DEFAULT clock_timestamp(),expires_at timestamptz NOT NULL,claimed_at timestamptz,
    CHECK(expires_at>issued_at AND expires_at<=issued_at+interval '3 minutes')
);
CREATE TABLE investment_os_internal.eodhd_quota_daily(
    quota_date date PRIMARY KEY,reserved_calls int NOT NULL CHECK(reserved_calls BETWEEN 0 AND 20),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE investment_os_internal.eodhd_series_gate(
    instrument_id uuid,provider_symbol text,indicator_code text,candidate_id bigint,
    currency text,status text,evidence jsonb,updated_at timestamptz
);
CREATE TABLE investment_os_internal.eodhd_quality_exceptions(
    instrument_id uuid,provider_symbol text,indicator_code text,status text,observation_date date
);
CREATE TABLE public.market_source_candidates(
    candidate_id bigint,indicator_code text,automation_status text,access_cost_pln numeric
);
CREATE TABLE public.market_indicators(indicator_code text,is_enabled boolean);
INSERT INTO public.market_source_candidates VALUES
    (1,'DR_SCOPE_ETF_DAILY_CLOSE_RAW','APPROVED',0),(2,'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED','APPROVED',0);
INSERT INTO public.market_indicators SELECT indicator_code,true FROM public.market_source_candidates;
INSERT INTO investment_os_internal.eodhd_series_gate
SELECT '00000000-0000-0000-0000-000000000001','IUIT.LSE',indicator_code,candidate_id,'USD',
    'APPROVED','{"production_approved":true}'::jsonb,clock_timestamp()
FROM public.market_source_candidates;
INSERT INTO vault.decrypted_secrets VALUES('br_control_eodhd_route_iuit_v1',
    '{"process_id":"B.EODHD.IUIT.001","ticker":"IUIT","symbol":"IUIT.LSE","currency":"USD",
      "source_profile":"EODHD_CURRENT_EOD_V1","receipt_contract":"BR_EODHD_CLAIMED_RECEIPT_V1",
      "approved":true,"raw_retention_approved":true,"retention_evidence":"SYNTHETIC_TEST_ONLY"}');
