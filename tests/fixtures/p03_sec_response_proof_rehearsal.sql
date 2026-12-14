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
    signature text := 'investment_os_internal.br_bronze_sec_response_proof_v1('
        || 'date,integer,bigint,text,timestamptz,timestamptz,bigint,timestamptz,'
        || 'integer,boolean,boolean,text)';
    first_proof jsonb;
    second_proof jsonb;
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
        result := investment_os_internal.br_bronze_sec_response_proof_v1(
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
        ('wrong_request',d,1,101::bigint,url,dispatched,
            dispatched+interval '1 minute',102::bigint,dispatched+interval '1 second',200,false,false,content),
        ('wrong_url',d,1,101,url||'?x=1',dispatched,
            dispatched+interval '1 minute',101,dispatched+interval '1 second',200,false,false,content),
        ('future_response',d,1,101,url,dispatched,
            dispatched+interval '1 minute',101,dispatched+interval '2 minutes',200,false,false,content),
        ('pre_dispatch',d,1,101,url,dispatched,
            dispatched+interval '1 minute',101,dispatched-interval '1 second',200,false,false,content),
        ('missing_time',d,1,101,url,dispatched,dispatched+interval '1 minute',101,NULL,200,false,false,content),
        ('orphan_body',d,1,101,url,dispatched,dispatched+interval '1 minute',NULL,NULL,NULL,NULL,NULL,content),
        ('invalid_attempt',d,4,101,url,dispatched,
            dispatched+interval '1 minute',101,dispatched+interval '1 second',200,false,false,content),
        ('invalid_id',d,1,0,url,dispatched,
            dispatched+interval '1 minute',0,dispatched+interval '1 second',200,false,false,content),
        ('bad_cutoff',d,1,101,url,dispatched,dispatched-interval '1 minute',NULL,NULL,NULL,NULL,NULL,NULL),
        ('pre_window',d,1,101,url,dispatched-interval '1 minute',dispatched,101,dispatched,200,false,false,content),
        ('unknown_error',d,1,101,url,dispatched,
            dispatched+interval '1 minute',101,dispatched+interval '1 second',200,false,NULL,content),
        ('old_date',DATE '2026-12-04',1,101,replace(url,'20261211','20261204'),dispatched,
            dispatched+interval '1 minute',101,dispatched+interval '1 second',200,false,false,content)
    ) t(label,dt,attempt,rq,u,dispatch,cutoff,rid,received,http_status,timed_out,transport_error,body) LOOP
        rejected := false;
        BEGIN
            PERFORM investment_os_internal.br_bronze_sec_response_proof_v1(
                v.dt,v.attempt,v.rq,v.u,v.dispatch,v.cutoff,v.rid,v.received,
                v.http_status,v.timed_out,v.transport_error,v.body);
        EXCEPTION WHEN OTHERS THEN
            rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'Invalid response accepted: %',v.label; END IF;
        rejected_count := rejected_count+1;
    END LOOP;
    first_proof := investment_os_internal.br_bronze_sec_response_proof_v1(
        d,1,101,url,dispatched,dispatched+interval '1 minute',101,
        dispatched+interval '1 second',200,false,false,content);
    PERFORM set_config('TimeZone','America/New_York',true);
    PERFORM set_config('DateStyle','SQL, DMY',true);
    second_proof := investment_os_internal.br_bronze_sec_response_proof_v1(
        d,1,101,url,dispatched,dispatched+interval '1 minute',101,
        dispatched+interval '1 second',200,false,false,content);
    -- A timestamptz rendered into JSON uses the session zone; compare instants.
    IF first_proof - 'retrieved_at' IS DISTINCT FROM second_proof - 'retrieved_at'
        OR (first_proof->>'retrieved_at')::timestamptz IS DISTINCT FROM
            (second_proof->>'retrieved_at')::timestamptz THEN
        RAISE EXCEPTION 'TimeZone or DateStyle changed response identity';
    END IF;
    second_proof := investment_os_internal.br_bronze_sec_response_proof_v1(
        d,1,101,url,dispatched,dispatched+interval '1 minute',101,
        dispatched+interval '1 second',200,false,false,content||'x');
    IF first_proof->>'response_sha256' IS NOT DISTINCT FROM second_proof->>'response_sha256' THEN
        RAISE EXCEPTION 'Changed response has same digest';
    END IF;
    IF accepted_count<>12 OR rejected_count<>12 THEN RAISE EXCEPTION 'Fixture incomplete'; END IF;
    IF has_function_privilege('anon',
        signature,'EXECUTE')
        OR has_function_privilege('authenticated',
        signature,'EXECUTE')
        OR has_function_privilege('service_role',
        signature,'EXECUTE') THEN
        RAISE EXCEPTION 'Client ACL mismatch';
    END IF;
END
$test$;
