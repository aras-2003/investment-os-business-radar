-- Synthetic TEST only: no route, capture persistence or source authorization.
BEGIN;
SET LOCAL statement_timeout = '15s';
CREATE SCHEMA p03_sec_response_rehearsal;
CREATE FUNCTION p03_sec_response_rehearsal.validate_response(
    p_index_date date, p_attempt integer, p_request_id bigint, p_source_url text,
    p_dispatched_at timestamptz, p_as_of timestamptz, p_response_id bigint,
    p_response_at timestamptz, p_http_status integer, p_timed_out boolean,
    p_transport_error boolean, p_content text
)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    expected_url text;
    response_bytes bytea;
    dispatch_date date;
BEGIN
    IF p_index_date IS NULL OR NOT isfinite(p_index_date)
        OR p_attempt IS NULL OR p_attempt NOT BETWEEN 1 AND 3
        OR p_request_id IS NULL OR p_request_id <= 0
        OR p_dispatched_at IS NULL OR NOT isfinite(p_dispatched_at)
        OR p_as_of IS NULL OR NOT isfinite(p_as_of) OR p_as_of < p_dispatched_at THEN
        RAISE EXCEPTION 'Invalid SEC reservation identity';
    END IF;
    dispatch_date := (p_dispatched_at AT TIME ZONE 'America/New_York')::date;
    expected_url := 'https://www.sec.gov/Archives/edgar/daily-index/'
        || extract(year FROM p_index_date)::int || '/QTR'
        || extract(quarter FROM p_index_date)::int || '/master.'
        || to_char(p_index_date,'YYYYMMDD') || '.idx';
    IF p_source_url IS DISTINCT FROM expected_url
        OR p_index_date NOT BETWEEN dispatch_date - 7 AND dispatch_date - 1
        OR extract(isodow FROM p_index_date) > 5
        OR (p_dispatched_at AT TIME ZONE 'America/New_York')::time < TIME '04:00' THEN
        RAISE EXCEPTION 'Invalid SEC reservation scope';
    END IF;
    IF p_response_id IS NULL THEN
        IF p_response_at IS NOT NULL OR p_http_status IS NOT NULL
            OR p_timed_out IS NOT NULL OR p_transport_error IS NOT NULL
            OR p_content IS NOT NULL THEN
            RAISE EXCEPTION 'Response fields without matching request';
        END IF;
        RETURN jsonb_build_object('status', CASE
            WHEN p_as_of-p_dispatched_at < interval '10 minutes' THEN 'PENDING_HTTP'
            ELSE 'RESPONSE_EXPIRED' END);
    END IF;
    IF p_response_id <> p_request_id OR p_response_at IS NULL
        OR NOT isfinite(p_response_at) OR p_response_at < p_dispatched_at
        OR p_response_at > p_as_of OR p_transport_error IS NULL THEN
        RAISE EXCEPTION 'Unbound SEC response identity or timestamp';
    END IF;
    IF p_http_status IS DISTINCT FROM 200 OR coalesce(p_timed_out,false)
        OR p_transport_error OR p_content IS NULL THEN
        RETURN jsonb_build_object('status','RESPONSE_INVALID');
    END IF;
    IF octet_length(p_content) NOT BETWEEN 1000 AND 15000000 THEN
        RETURN jsonb_build_object('status','RESPONSE_INVALID');
    END IF;
    response_bytes := convert_to(p_content,'UTF8');
    IF octet_length(response_bytes) NOT BETWEEN 1000 AND 15000000 THEN
        RETURN jsonb_build_object('status','RESPONSE_INVALID');
    END IF;
    RETURN jsonb_build_object('status','RESPONSE_READY',
        'request_id',p_request_id,'index_date',to_char(p_index_date,'YYYY-MM-DD'),
        'source_url',expected_url,'retrieved_at',p_response_at,
        'response_hash_basis','DECODED_HTTP_TEXT_UTF8',
        'response_sha256',encode(sha256(response_bytes),'hex'),
        'response_bytes',octet_length(response_bytes));
END
$$;
REVOKE ALL ON FUNCTION p03_sec_response_rehearsal.validate_response(
    date,integer,bigint,text,timestamptz,timestamptz,bigint,timestamptz,integer,
    boolean,boolean,text
) FROM PUBLIC, anon, authenticated, service_role;
DO $test$
DECLARE
    d date := DATE '2026-12-11';
    dispatched timestamptz := TIMESTAMPTZ '2026-12-14 09:00:00+00';
    url text := 'https://www.sec.gov/Archives/edgar/daily-index/2026/QTR4/master.20261211.idx';
    content text := repeat('x',1000) || 'é';
    v record;
    result jsonb;
    accepted_count int := 0;
    rejected_count int := 0;
    rejected boolean;
BEGIN
    FOR v IN SELECT * FROM (VALUES
        ('pending',599,NULL::bigint,NULL::int,NULL::int,NULL::boolean,NULL::boolean,NULL::text,'PENDING_HTTP'),
        ('expired',600,NULL,NULL,NULL,NULL,NULL,NULL,'RESPONSE_EXPIRED'),
        ('success',600,101,2,200,false,false,content,'RESPONSE_READY'),
        ('observed_late',620,101,610,200,false,false,content,'RESPONSE_READY'),
        ('denied',30,101,2,403,false,false,content,'RESPONSE_INVALID'),
        ('timeout',30,101,2,200,true,false,content,'RESPONSE_INVALID'),
        ('error',30,101,2,200,false,true,content,'RESPONSE_INVALID'),
        ('missing_status',30,101,2,NULL,false,false,content,'RESPONSE_INVALID'),
        ('empty',30,101,2,200,false,false,'','RESPONSE_INVALID'),
        ('short',30,101,2,200,false,false,'abc','RESPONSE_INVALID'),
        ('no_body',30,101,2,200,false,false,NULL,'RESPONSE_INVALID'),
        ('unknown_timeout',30,101,2,200,NULL,false,content,'RESPONSE_READY')
    ) t(label,seconds,rid,response_seconds,http_status,timed_out,transport_error,body,expected) LOOP
        result := p03_sec_response_rehearsal.validate_response(
            d,1,101,url,dispatched,dispatched+v.seconds*interval '1 second',
            v.rid,dispatched+v.response_seconds*interval '1 second',
            v.http_status,v.timed_out,v.transport_error,v.body);
        IF result->>'status' IS DISTINCT FROM v.expected THEN
            RAISE EXCEPTION 'Unexpected response classification: %',v.label;
        END IF;
        IF v.expected='RESPONSE_READY' AND (
            result->>'response_hash_basis' IS DISTINCT FROM 'DECODED_HTTP_TEXT_UTF8'
            OR result->>'response_sha256' IS DISTINCT FROM encode(sha256(convert_to(content,'UTF8')),'hex')
            OR (result->>'response_bytes')::int <> 1002
            OR result ? 'body') THEN
            RAISE EXCEPTION 'Invalid response proof';
        END IF;
        IF v.expected<>'RESPONSE_READY' AND result ? 'response_sha256' THEN
            RAISE EXCEPTION 'Non-ready response became capture evidence';
        END IF;
        accepted_count := accepted_count+1;
    END LOOP;
    FOR v IN SELECT * FROM (VALUES
        ('wrong_request',d,1,101::bigint,url,dispatched,dispatched+interval '1 minute',102::bigint,dispatched+interval '1 second',200,false,false,content),
        ('wrong_url',d,1,101,url||'?x=1',dispatched,dispatched+interval '1 minute',101,dispatched+interval '1 second',200,false,false,content),
        ('future_response',d,1,101,url,dispatched,dispatched+interval '1 minute',101,dispatched+interval '2 minutes',200,false,false,content),
        ('pre_dispatch',d,1,101,url,dispatched,dispatched+interval '1 minute',101,dispatched-interval '1 second',200,false,false,content),
        ('missing_time',d,1,101,url,dispatched,dispatched+interval '1 minute',101,NULL,200,false,false,content),
        ('orphan_body',d,1,101,url,dispatched,dispatched+interval '1 minute',NULL,NULL,NULL,NULL,NULL,content),
        ('invalid_attempt',d,4,101,url,dispatched,dispatched+interval '1 minute',101,dispatched+interval '1 second',200,false,false,content),
        ('invalid_id',d,1,0,url,dispatched,dispatched+interval '1 minute',0,dispatched+interval '1 second',200,false,false,content),
        ('bad_cutoff',d,1,101,url,dispatched,dispatched-interval '1 minute',NULL,NULL,NULL,NULL,NULL,NULL),
        ('pre_window',d,1,101,url,dispatched-interval '1 minute',dispatched,101,dispatched,200,false,false,content),
        ('unknown_error',d,1,101,url,dispatched,dispatched+interval '1 minute',101,dispatched+interval '1 second',200,false,NULL,content),
        ('old_date',DATE '2026-12-04',1,101,replace(url,'20261211','20261204'),dispatched,dispatched+interval '1 minute',101,dispatched+interval '1 second',200,false,false,content)
    ) t(label,dt,attempt,rq,u,dispatch,cutoff,rid,received,http_status,timed_out,transport_error,body) LOOP
        rejected := false;
        BEGIN
            PERFORM p03_sec_response_rehearsal.validate_response(
                v.dt,v.attempt,v.rq,v.u,v.dispatch,v.cutoff,v.rid,v.received,
                v.http_status,v.timed_out,v.transport_error,v.body);
        EXCEPTION WHEN OTHERS THEN
            rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'Invalid response accepted: %',v.label; END IF;
        rejected_count := rejected_count+1;
    END LOOP;
    IF accepted_count<>12 OR rejected_count<>12 THEN RAISE EXCEPTION 'Fixture incomplete'; END IF;
    IF has_function_privilege('anon',
        'p03_sec_response_rehearsal.validate_response(date,integer,bigint,text,timestamptz,timestamptz,bigint,timestamptz,integer,boolean,boolean,text)','EXECUTE')
        OR has_function_privilege('authenticated',
        'p03_sec_response_rehearsal.validate_response(date,integer,bigint,text,timestamptz,timestamptz,bigint,timestamptz,integer,boolean,boolean,text)','EXECUTE')
        OR has_function_privilege('service_role',
        'p03_sec_response_rehearsal.validate_response(date,integer,bigint,text,timestamptz,timestamptz,bigint,timestamptz,integer,boolean,boolean,text)','EXECUTE') THEN
        RAISE EXCEPTION 'Client ACL mismatch';
    END IF;
END
$test$;
ROLLBACK;
SELECT to_regnamespace('p03_sec_response_rehearsal') IS NULL AS rollback_clean,
    '12 classifications + 12 rejections' AS outcome;
