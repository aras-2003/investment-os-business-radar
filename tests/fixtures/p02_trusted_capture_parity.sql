-- Focused synthetic SPY transport; full four-page actual-parser parity is separate.
DO $test$
DECLARE
    t timestamptz:=clock_timestamp()-interval '1 second';
    d date:=(t AT TIME ZONE 'America/New_York')::date-1;
    u text:='https://etfiq.com/funds/spy/technical/';
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    html text;
    eid uuid;
    result jsonb;
    replay jsonb;
BEGIN
    html:='<link rel="canonical" href="'||u||'"><script>{"dateModified":"'||d||'"}</script>'
        ||'<div aria-label="SPY daily chart, 200 days to '||to_char(d,'Mon DD, YYYY')
        ||': close, adjusted for distributions, 102.5, 50-day average 101, 200-day average 100"></div>'
        ||'<tr data-tz-ma="SMA 200" data-tz-v="100"><span>+2.5%</span></tr>'||repeat(' ',10000);
    INSERT INTO market_indicators VALUES('DR_EQ_SPY_MA200_DISTANCE',true);
    INSERT INTO market_source_candidates VALUES(
        'DR_EQ_SPY_MA200_DISTANCE','ETFIQ computed metrics','APPROVED',0,u);
    INSERT INTO decision_radar_source_occurrences VALUES(7,'DR_EQ_SPY_MA200_DISTANCE',d,'ETFIQ_COMPUTED',
        'ETFIQ computed metrics',ARRAY[d],'ETFIQ '||d::text,'GLOBAL',
        t-interval '1 hour',t-interval '1 hour',t-interval '1 hour');
    INSERT INTO etfiq_queue VALUES(7,'DUE',t-interval '1 hour');
    INSERT INTO etfiq_fetch_log VALUES(k,'DUE','REQUESTED',t,t,
        jsonb_build_array(jsonb_build_object('kind','SPY','url',u,'request_id',101)),
        ARRAY[7]::bigint[],NULL);
    SELECT execution_id INTO STRICT eid FROM pg_temp.br_control_execution_v1 WHERE request_id=101;
    IF pg_temp.br_bronze_etfiq_capture_reserved_v1(eid)->>'status'<>'PENDING'
    THEN RAISE EXCEPTION 'CAPTURE_PENDING'; END IF;
    INSERT INTO _http_response VALUES(101,503,false,NULL,t,html);
    IF pg_temp.br_bronze_etfiq_capture_reserved_v1(eid)->>'status'<>'RESPONSE_INVALID'
    THEN RAISE EXCEPTION 'CAPTURE_HTTP'; END IF;
    UPDATE _http_response SET status_code=200;
    UPDATE market_source_candidates SET automation_status='REVOKED';
    IF pg_temp.br_bronze_etfiq_capture_reserved_v1(eid)->>'status'<>'NO_ELIGIBLE_TARGETS'
    THEN RAISE EXCEPTION 'CAPTURE_AUTHORITY'; END IF;
    UPDATE market_source_candidates SET automation_status='APPROVED';
    BEGIN
        PERFORM pg_temp.br_bronze_etfiq_capture_reserved_v1(eid);
        RAISE EXCEPTION 'CAPTURE_ROLLBACK_PROBE';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'CAPTURE_ROLLBACK_PROBE' THEN RAISE; END IF;
    END;
    IF EXISTS(SELECT 1 FROM pg_temp.br_bronze_capture_v1)
        OR EXISTS(SELECT 1 FROM pg_temp.br_bronze_retrieval_event_v1)
    THEN RAISE EXCEPTION 'CAPTURE_ROLLBACK'; END IF;
    result:=pg_temp.br_bronze_etfiq_capture_reserved_v1(eid);
    IF result->>'status' IS DISTINCT FROM 'CAPTURED' OR result->>'inserted' IS DISTINCT FROM '1'
        OR result#>>'{envelope,response_sha256}' IS DISTINCT FROM encode(sha256(convert_to(html,'UTF8')),'hex')
        OR result#>>'{envelope,rows,0,value}' IS DISTINCT FROM '2.5'
        OR NOT EXISTS(SELECT 1 FROM pg_temp.br_bronze_retrieval_event_v1
            WHERE execution_id=eid AND control_request_id=101 AND capture_id=(result->>'capture_id')::uuid
            AND response_sha256=encode(sha256(convert_to(html,'UTF8')),'hex')
            AND response_hash_basis='DECODED_HTTP_TEXT_UTF8')
    THEN RAISE EXCEPTION 'CAPTURE_IDENTITY %',result->>'status'; END IF;
    DELETE FROM _http_response;
    replay:=pg_temp.br_bronze_etfiq_capture_reserved_v1(eid);
    IF replay->>'status' IS DISTINCT FROM 'ALREADY_RECORDED'
        OR replay->>'capture_id' IS DISTINCT FROM result->>'capture_id'
        OR replay->'envelope' IS DISTINCT FROM result->'envelope'
    THEN RAISE EXCEPTION 'CAPTURE_REPLAY'; END IF;
    BEGIN
        UPDATE etfiq_fetch_log SET original_due_ids=ARRAY[8]::bigint[],due_ids=ARRAY[8]::bigint[];
        PERFORM pg_temp.br_bronze_etfiq_capture_reserved_v1(eid);
        RAISE EXCEPTION 'UNEXPECTED_SCOPE';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_BATCH_SCOPE' THEN RAISE; END IF;
    END;
    IF (SELECT count(*) FROM pg_temp.br_bronze_capture_v1)<>1
        OR (SELECT count(*) FROM pg_temp.br_bronze_retrieval_event_v1)<>1
        OR (SELECT state FROM pg_temp.br_control_execution_v1 WHERE execution_id=eid)<>'REQUESTED'
        OR has_function_privilege('anon','pg_temp.br_bronze_etfiq_capture_reserved_v1(uuid)','EXECUTE')
        OR has_function_privilege('authenticated','pg_temp.br_bronze_etfiq_capture_reserved_v1(uuid)','EXECUTE')
        OR has_function_privilege('service_role','pg_temp.br_bronze_etfiq_capture_reserved_v1(uuid)','EXECUTE')
    THEN RAISE EXCEPTION 'CAPTURE_FINAL'; END IF;
    RAISE NOTICE 'PASS: trusted capture, exact response event, pending, HTTP error, authority, '
        'rollback, replay, scope, ACL';
END;
$test$;
