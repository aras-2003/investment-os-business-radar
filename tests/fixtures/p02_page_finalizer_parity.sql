-- One-page synthetic transport; exact admitted capture, writer, binder and terminal guard.
CREATE TRIGGER p02_page_finalizer_receipt BEFORE INSERT ON decision_radar_ingestion_receipts
FOR EACH ROW EXECUTE FUNCTION pg_temp.br_etfiq_bind_page_receipt_v1();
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
    result:=pg_temp.br_control_finalize_etfiq_page_v1(eid);
    IF result->>'status' IS DISTINCT FROM 'NOT_FINALIZED'
        OR result->>'transport_status' IS DISTINCT FROM 'PENDING'
    THEN RAISE EXCEPTION 'FINALIZER_PENDING'; END IF;
    INSERT INTO _http_response VALUES(101,503,false,NULL,t,html);
    result:=pg_temp.br_control_finalize_etfiq_page_v1(eid);
    IF result->>'status' IS DISTINCT FROM 'NOT_FINALIZED'
        OR result->>'transport_status' IS DISTINCT FROM 'RESPONSE_INVALID'
    THEN RAISE EXCEPTION 'FINALIZER_HTTP'; END IF;
    UPDATE _http_response SET status_code=200;
    UPDATE market_source_candidates SET automation_status='REVOKED';
    result:=pg_temp.br_control_finalize_etfiq_page_v1(eid);
    IF result->>'status' IS DISTINCT FROM 'NOT_FINALIZED'
        OR result->>'transport_status' IS DISTINCT FROM 'NO_ELIGIBLE_TARGETS'
    THEN RAISE EXCEPTION 'FINALIZER_AUTHORITY'; END IF;
    UPDATE market_source_candidates SET automation_status='APPROVED';
    BEGIN
        PERFORM pg_temp.br_bronze_etfiq_capture_reserved_v1(eid);
        PERFORM pg_temp.br_control_finalize_etfiq_page_v1(eid);
        RAISE EXCEPTION 'UNEXPECTED_PARTIAL';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_FINALIZE_PARTIAL_PRIOR' THEN RAISE; END IF;
    END;
    BEGIN
        ALTER TABLE decision_radar_ingestion_receipts DISABLE TRIGGER p02_page_finalizer_receipt;
        PERFORM pg_temp.br_control_finalize_etfiq_page_v1(eid);
        RAISE EXCEPTION 'UNEXPECTED_UNBOUND';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_RECEIPT_BINDING' THEN RAISE; END IF;
    END;
    BEGIN
        result:=pg_temp.br_control_finalize_etfiq_page_v1(eid);
        IF result->>'status' IS DISTINCT FROM 'FINALIZED'
            OR result->>'saved' IS DISTINCT FROM '1'
            OR (SELECT state FROM pg_temp.br_control_execution_v1 WHERE execution_id=eid)<>'SUCCEEDED'
        THEN RAISE EXCEPTION 'FINALIZER_PROBE'; END IF;
        RAISE EXCEPTION 'FINALIZER_ROLLBACK_PROBE';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'FINALIZER_ROLLBACK_PROBE' THEN RAISE; END IF;
    END;
    IF EXISTS(SELECT 1 FROM pg_temp.br_bronze_capture_v1)
        OR EXISTS(SELECT 1 FROM pg_temp.br_bronze_retrieval_event_v1)
        OR EXISTS(SELECT 1 FROM market_observations)
        OR EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts)
        OR (SELECT state FROM pg_temp.br_control_execution_v1 WHERE execution_id=eid)<>'REQUESTED'
    THEN RAISE EXCEPTION 'FINALIZER_ROLLBACK'; END IF;
    result:=pg_temp.br_control_finalize_etfiq_page_v1(eid);
    IF result->>'status' IS DISTINCT FROM 'FINALIZED' OR result->>'state' IS DISTINCT FROM 'SUCCEEDED'
        OR result->>'saved' IS DISTINCT FROM '1' OR result->>'receipts' IS DISTINCT FROM '1'
        OR result->>'inserted' IS DISTINCT FROM '1'
        OR NOT EXISTS(SELECT 1 FROM pg_temp.br_control_execution_v1 e
            JOIN pg_temp.br_bronze_retrieval_event_v1 r USING(execution_id)
            WHERE e.execution_id=eid AND e.state='SUCCEEDED' AND e.result_ref=r.capture_id
                AND r.response_sha256=encode(sha256(convert_to(html,'UTF8')),'hex'))
        OR NOT EXISTS(SELECT 1 FROM market_observations
            WHERE indicator_code='DR_EQ_SPY_MA200_DISTANCE' AND observed_value=2.5)
        OR NOT EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts
            WHERE run_key='AUTO-ETFIQ-PAGE-'||eid AND status='SAVED_VERIFIED'
                AND notes->>'provenance_kind'='AUTOMATED_WORKER_BOUND')
    THEN RAISE EXCEPTION 'FINALIZER_PUBLICATION %',result; END IF;
    DELETE FROM _http_response;
    replay:=pg_temp.br_control_finalize_etfiq_page_v1(eid);
    IF replay->>'status' IS DISTINCT FROM 'ALREADY_TERMINAL'
        OR replay->>'capture_id' IS DISTINCT FROM result->>'capture_id'
        OR (SELECT count(*) FROM pg_temp.br_bronze_capture_v1)<>1
        OR (SELECT count(*) FROM pg_temp.br_bronze_retrieval_event_v1)<>1
        OR (SELECT count(*) FROM market_observations)<>1
        OR (SELECT count(*) FROM decision_radar_ingestion_receipts)<>1
        OR has_function_privilege('anon','pg_temp.br_control_finalize_etfiq_page_v1(uuid)','EXECUTE')
        OR has_function_privilege('authenticated','pg_temp.br_control_finalize_etfiq_page_v1(uuid)','EXECUTE')
        OR has_function_privilege('service_role','pg_temp.br_control_finalize_etfiq_page_v1(uuid)','EXECUTE')
    THEN RAISE EXCEPTION 'FINALIZER_REPLAY_ACL'; END IF;
    RAISE NOTICE 'PASS: page finalizer capture/event/fact/receipt/terminal atomicity, '
        'pending, invalid response, authority, partial prior, unbound receipt, rollback, replay, ACL';
END;
$test$;
