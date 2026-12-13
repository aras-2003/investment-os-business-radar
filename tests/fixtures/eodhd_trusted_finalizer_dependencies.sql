-- Disposable only; mock private vault and pg_net. No network or production credentials.
CREATE SCHEMA investment_os_internal;
CREATE SCHEMA vault;
CREATE SCHEMA net;
CREATE TABLE vault.decrypted_secrets(name text,decrypted_secret text);
CREATE TABLE net._http_response(id bigint PRIMARY KEY,created timestamptz,status_code int,
    timed_out boolean,error_msg text,content text);
CREATE TABLE investment_os_internal.br_control_execution_v1(
    execution_id uuid PRIMARY KEY,process_id text NOT NULL,slot_at timestamptz NOT NULL,
    request_id bigint UNIQUE NOT NULL,claim_sha256 text,requested_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,claimed_at timestamptz,finished_at timestamptz,
    state text NOT NULL DEFAULT 'REQUESTED',result_ref uuid,reason text,
    transport_kind text DEFAULT 'EDGE_CLAIM',response_role text DEFAULT 'RECEIPT',
    CHECK(requested_at<expires_at),
    CHECK((state='REQUESTED' AND finished_at IS NULL AND result_ref IS NULL AND reason IS NULL)
        OR (state='SUCCEEDED' AND claimed_at IS NOT NULL AND finished_at IS NOT NULL
            AND result_ref IS NOT NULL AND reason IS NULL)
        OR (state='FAILED' AND finished_at IS NOT NULL AND result_ref IS NULL AND reason IN
            ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED','AUTHORIZATION_REVOKED')))
);
CREATE TABLE investment_os_internal.br_bronze_capture_v1(
    capture_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),source_profile text NOT NULL,
    source_url text NOT NULL,retrieved_at timestamptz NOT NULL,recorded_at timestamptz NOT NULL,
    media_type text NOT NULL,parser_version text NOT NULL,body bytea NOT NULL,
    body_sha256 text GENERATED ALWAYS AS (encode(sha256(body),'hex')) STORED,
    CHECK(retrieved_at<=recorded_at),UNIQUE(source_profile,body_sha256),
    CHECK(source_profile='EODHD_CURRENT_EOD_V1' AND media_type='application/json'
        AND parser_version='1.0.0' AND octet_length(body) BETWEEN 1 AND 1048576)
);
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
