-- Synthetic disposable PostgreSQL only. Not a migration or runtime authority.
CREATE SCHEMA p03_test;
REVOKE ALL ON SCHEMA p03_test FROM PUBLIC, anon, authenticated, service_role;
CREATE TABLE p03_test.authority (
    singleton boolean PRIMARY KEY CHECK (singleton),
    enabled boolean NOT NULL
);
INSERT INTO p03_test.authority VALUES (true, true);
CREATE TABLE p03_test.reservation (
    request_id bigint PRIMARY KEY,
    index_date date NOT NULL,
    attempt_no integer NOT NULL CHECK (attempt_no BETWEEN 1 AND 3),
    source_url text NOT NULL,
    dispatched_at timestamptz NOT NULL,
    state text NOT NULL DEFAULT 'REQUESTED' CHECK (state IN ('REQUESTED','SUCCEEDED','FAILED')),
    result_ref bigint,
    reason text,
    UNIQUE (index_date, attempt_no),
    CHECK ((state = 'SUCCEEDED') = (result_ref IS NOT NULL))
);
CREATE TABLE p03_test.response (
    request_id bigint PRIMARY KEY REFERENCES p03_test.reservation,
    retrieved_at timestamptz NOT NULL,
    http_status integer NOT NULL,
    timed_out boolean NOT NULL,
    transport_error boolean NOT NULL,
    body text NOT NULL
);
CREATE TABLE p03_test.capture (
    capture_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_url text NOT NULL,
    body bytea NOT NULL,
    body_sha256 text GENERATED ALWAYS AS (encode(sha256(body),'hex')) STORED,
    UNIQUE (source_url, body_sha256)
);
CREATE TABLE p03_test.event (
    request_id bigint PRIMARY KEY REFERENCES p03_test.reservation,
    capture_id bigint NOT NULL REFERENCES p03_test.capture,
    response_sha256 text NOT NULL,
    hash_basis text NOT NULL CHECK (hash_basis = 'DECODED_HTTP_TEXT_UTF8'),
    retrieved_at timestamptz NOT NULL
);
CREATE TABLE p03_test.index_check (
    request_id bigint PRIMARY KEY REFERENCES p03_test.event,
    index_date date NOT NULL,
    candidates jsonb NOT NULL,
    source_rows integer NOT NULL CHECK (source_rows > 0),
    parsed_rows integer NOT NULL,
    CHECK (source_rows = parsed_rows),
    CHECK (request_id <> 105)
);
CREATE FUNCTION p03_test.settle(p_request bigint, p_as_of timestamptz)
RETURNS text
LANGUAGE plpgsql SECURITY INVOKER SET search_path = ''
AS $$
DECLARE
    job p03_test.reservation%ROWTYPE;
    response p03_test.response%ROWTYPE;
    permitted boolean;
    proof jsonb;
    payload bytea;
    projected jsonb;
    cap_id bigint;
BEGIN
    SELECT * INTO STRICT job FROM p03_test.reservation
    WHERE request_id = p_request FOR UPDATE;
    IF job.state <> 'REQUESTED' THEN
        IF job.state = 'SUCCEEDED' AND NOT EXISTS (
            SELECT 1 FROM p03_test.event e
            JOIN p03_test.capture c USING (capture_id)
            JOIN p03_test.index_check i USING (request_id)
            WHERE e.request_id = p_request AND c.capture_id = job.result_ref
                AND e.response_sha256 = c.body_sha256 AND i.index_date = job.index_date
        ) THEN
            RAISE EXCEPTION 'Terminal reference mismatch';
        END IF;
        RETURN 'ALREADY_TERMINAL';
    END IF;
    SELECT enabled INTO STRICT permitted FROM p03_test.authority WHERE singleton FOR SHARE;
    IF NOT permitted THEN
        UPDATE p03_test.reservation SET state = 'FAILED', reason = 'AUTHORIZATION_REVOKED'
        WHERE request_id = p_request;
        RETURN 'AUTHORIZATION_REVOKED';
    END IF;
    SELECT * INTO response FROM p03_test.response WHERE request_id = p_request;
    proof := investment_os_internal.br_bronze_sec_response_proof_v1(
        job.index_date,job.attempt_no,p_request,job.source_url,job.dispatched_at,p_as_of,
        response.request_id,response.retrieved_at,response.http_status,response.timed_out,
        response.transport_error,response.body);
    IF proof->>'status' = 'PENDING_HTTP' THEN RETURN 'PENDING_HTTP'; END IF;
    IF proof->>'status' <> 'RESPONSE_READY' THEN
        UPDATE p03_test.reservation SET state = 'FAILED', reason = proof->>'status'
        WHERE request_id = p_request;
        RETURN proof->>'status';
    END IF;
    BEGIN
        payload := convert_to(response.body,'UTF8');
        projected := investment_os_internal.br_silver_sec_daily_index_project_v1(
            investment_os_internal.br_bronze_sec_decode_daily_index_v1(payload,job.index_date),
            job.index_date,ARRAY['0000000001','0000000002']);
        INSERT INTO p03_test.capture (source_url,body) VALUES (job.source_url,payload)
        ON CONFLICT (source_url,body_sha256) DO NOTHING;
        SELECT capture_id INTO STRICT cap_id FROM p03_test.capture
        WHERE source_url = job.source_url AND body_sha256 = proof->>'response_sha256'
            AND body = payload;
        INSERT INTO p03_test.event (request_id,capture_id,response_sha256,hash_basis,retrieved_at)
        VALUES (p_request,cap_id,proof->>'response_sha256',proof->>'response_hash_basis',
            (proof->>'retrieved_at')::timestamptz);
        INSERT INTO p03_test.index_check (request_id,index_date,candidates,source_rows,parsed_rows)
        VALUES (p_request,job.index_date,projected->'candidates',
            (projected->>'source_rows')::int,(projected->>'parsed_rows')::int);
        IF NOT EXISTS (
            SELECT 1 FROM p03_test.index_check i WHERE i.request_id = p_request
                AND i.candidates = projected->'candidates' AND i.index_date = job.index_date
                AND i.source_rows = (projected->>'source_rows')::int
        ) THEN
            RAISE EXCEPTION 'Queue readback mismatch';
        END IF;
        UPDATE p03_test.reservation SET state = 'SUCCEEDED', result_ref = cap_id
        WHERE request_id = p_request;
    EXCEPTION WHEN OTHERS THEN
        UPDATE p03_test.reservation SET state = 'FAILED', reason = 'ADAPTER_REJECTED'
        WHERE request_id = p_request;
        RETURN 'ADAPTER_REJECTED';
    END;
    RETURN 'FINALIZED';
END
$$;
CREATE FUNCTION p03_test.counts(p_expected integer)
RETURNS boolean
LANGUAGE sql STABLE SET search_path = ''
AS $$
    SELECT (SELECT count(*) FROM p03_test.capture) = 1
        AND (SELECT count(*) FROM p03_test.event) = p_expected
        AND (SELECT count(*) FROM p03_test.index_check) = p_expected
        AND (SELECT count(*) FROM p03_test.reservation WHERE state = 'SUCCEEDED') = p_expected
        AND NOT EXISTS (
            SELECT 1 FROM p03_test.event e
            JOIN p03_test.capture c USING (capture_id)
            JOIN p03_test.reservation r USING (request_id)
            JOIN p03_test.index_check i USING (request_id)
            JOIN p03_test.response h USING (request_id)
            WHERE e.response_sha256 IS DISTINCT FROM c.body_sha256
                OR c.body IS DISTINCT FROM convert_to(h.body,'UTF8')
                OR r.result_ref IS DISTINCT FROM c.capture_id
                OR e.retrieved_at IS DISTINCT FROM h.retrieved_at
                OR i.index_date IS DISTINCT FROM r.index_date
                OR jsonb_array_length(i.candidates) <> 2
                OR i.source_rows <> 3 OR i.parsed_rows <> 3
        )
$$;
REVOKE ALL ON ALL TABLES IN SCHEMA p03_test FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA p03_test FROM PUBLIC, anon, authenticated, service_role;
INSERT INTO p03_test.reservation (request_id,index_date,attempt_no,source_url,dispatched_at)
SELECT id, dt, attempt,
    'https://www.sec.gov/Archives/edgar/daily-index/2026/QTR4/master.'||to_char(dt,'YYYYMMDD')||'.idx',
    TIMESTAMPTZ '2026-12-14 09:00:00+00'
FROM (VALUES (101,DATE '2026-12-11',1),(102,DATE '2026-12-11',2),
    (103,DATE '2026-12-10',1),(104,DATE '2026-12-09',1),(105,DATE '2026-12-08',1))
    AS v(id,dt,attempt);
INSERT INTO p03_test.response
SELECT request_id,dispatched_at+interval '2 seconds',200,false,false,
    'Last Data Received: Dec '||extract(day FROM index_date)::int||', 2026'||chr(10)
    ||repeat(' ',1000)||chr(10)||'CIK|Company Name|Form Type|Date Filed|File Name'||chr(10)
    ||'-----'||chr(10)
    ||'1|Example One|10-K|'||to_char(index_date,'YYYYMMDD')
    ||'|edgar/data/1/0000000001-26-000001.txt'||chr(10)
    ||'2|Example Two|10-K/A|'||to_char(index_date,'YYYYMMDD')
    ||'|edgar/data/2/0000000001-26-000001.txt'||chr(10)
    ||'3|Outside Scope|8-K|'||to_char(index_date,'YYYYMMDD')
    ||'|edgar/data/3/0000000003-26-000002.txt'||chr(10)
    ||CASE WHEN request_id = 103 THEN 'invalid tail' ELSE '' END
FROM p03_test.reservation;
