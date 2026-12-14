-- Isolated synthetic authority, transport response and legacy relation contract.
-- The actual legacy writer is rebound privately during hosted TEST, not copied here.
CREATE TABLE p03_pkg_rehearsal.sec_authority (
    singleton boolean PRIMARY KEY CHECK (singleton),
    enabled boolean NOT NULL,
    logical_byte_cap bigint NOT NULL CHECK (logical_byte_cap >= 0)
);
INSERT INTO p03_pkg_rehearsal.sec_authority VALUES (true,true,1000000);
CREATE TABLE p03_pkg_rehearsal.sec_scope (
    issuer_cik text PRIMARY KEY, ticker text NOT NULL, instrument_id uuid NOT NULL UNIQUE
);
INSERT INTO p03_pkg_rehearsal.sec_scope VALUES
    ('0000000001','SYNTH1','00000000-0000-0000-0000-000000000001'),
    ('0000000002','SYNTH2','00000000-0000-0000-0000-000000000002');
CREATE FUNCTION p03_pkg_rehearsal.sec_scope_v1()
RETURNS TABLE(issuer_cik text,ticker text,instrument_id uuid)
LANGUAGE sql STABLE SET search_path=''
AS $$
    SELECT issuer_cik, ticker, instrument_id
    FROM p03_pkg_rehearsal.sec_scope
$$;
CREATE TABLE p03_pkg_rehearsal.sec_index_fetch_log (
    index_date date NOT NULL, attempt_no integer NOT NULL,
    request_id bigint UNIQUE NOT NULL, source_url text NOT NULL,
    dispatched_at timestamptz NOT NULL, finished_at timestamptz,
    status text NOT NULL CHECK (status IN ('REQUESTED','VERIFIED','FAILED')),
    http_status integer, response_hash text, source_rows integer, parsed_rows integer,
    all_scope_rows integer, candidate_count integer, detail text, capture_batch text,
    PRIMARY KEY(index_date,attempt_no)
);
CREATE TABLE p03_pkg_rehearsal.sec_http_response (
    id bigint PRIMARY KEY, created timestamptz NOT NULL, status_code integer,
    timed_out boolean, error_msg text, content text
);
CREATE TABLE p03_pkg_rehearsal.sec_daily_index_checks (
    index_date date NOT NULL, capture_batch text NOT NULL, source_url text NOT NULL,
    checked_at timestamptz NOT NULL, source_row_count integer NOT NULL,
    parsed_row_count integer NOT NULL, all_scope_row_count integer NOT NULL,
    scope jsonb NOT NULL, candidates jsonb NOT NULL,
    PRIMARY KEY(index_date,capture_batch),
    CHECK (capture_batch <> 'SYNTH-105')
);
ALTER TABLE p03_pkg_rehearsal.sec_authority ENABLE ROW LEVEL SECURITY;
ALTER TABLE p03_pkg_rehearsal.sec_scope ENABLE ROW LEVEL SECURITY;
ALTER TABLE p03_pkg_rehearsal.sec_index_fetch_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE p03_pkg_rehearsal.sec_http_response ENABLE ROW LEVEL SECURITY;
ALTER TABLE p03_pkg_rehearsal.sec_daily_index_checks ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON ALL TABLES IN SCHEMA p03_pkg_rehearsal FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION p03_pkg_rehearsal.sec_scope_v1() FROM PUBLIC, anon, authenticated, service_role;
