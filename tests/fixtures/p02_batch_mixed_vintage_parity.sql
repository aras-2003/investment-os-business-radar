-- Mixed-vintage 214-target route rehearsal: real admitted functions, synthetic HTTP and queue.
CREATE TRIGGER p02_route_success_bind BEFORE INSERT ON pg_temp.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NOT (NEW.notes ? 'transport_failure_target'))
EXECUTE FUNCTION pg_temp.br_etfiq_bind_page_receipt_v1();
CREATE TRIGGER p02_route_failure_bind BEFORE INSERT ON pg_temp.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.notes ? 'transport_failure_target')
EXECUTE FUNCTION pg_temp.br_etfiq_bind_transport_failure_v1();
DO $test$
DECLARE
    t timestamptz:=clock_timestamp();
    s timestamptz:=pg_temp.decision_radar_warsaw_slot_v1(t,'FLOOR');
    d date:=(t AT TIME ZONE 'America/New_York')::date-1;
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    u text:='https://etfiq.com/funds/spy/technical/';
    v text:='https://etfiq.com/markets/';
    provider text:='ETFIQ computed metrics';
    html text;
    outcome jsonb;
    proof jsonb;
BEGIN
    html:='<link rel="canonical" href="'||u||'"><script>{"dateModified":"'||d||'"}</script>'
        ||'<div aria-label="SPY daily chart, 200 days to '||to_char(d,'Mon DD, YYYY')
        ||': close, adjusted for distributions, 102.5, 50-day average 101, 200-day average 100"></div>'
        ||'<tr data-tz-ma="SMA 200" data-tz-v="100"><span>+2.5%</span></tr>'||repeat(' ',10000);
    INSERT INTO pg_temp.market_indicators VALUES('DR_EQ_SPY_MA200_DISTANCE',true),('DR_EQ_VOO_TR1W',true);
    INSERT INTO pg_temp.market_source_candidates VALUES
        ('DR_EQ_SPY_MA200_DISTANCE',provider,'APPROVED',0,u),('DR_EQ_VOO_TR1W',provider,'APPROVED',0,v);
    INSERT INTO pg_temp.decision_radar_source_occurrences
    SELECT id,code,d,'ETFIQ_COMPUTED',provider,ARRAY[d],'ETFIQ '||d::text,'GLOBAL',
        least(t,s)-interval '1 hour',least(t,s)-interval '1 hour',least(t,s)-interval '1 hour'
    FROM (VALUES(7,'DR_EQ_SPY_MA200_DISTANCE'),(8,'DR_EQ_VOO_TR1W')) x(id,code);
    INSERT INTO pg_temp.etfiq_queue VALUES
        (7,'DUE',least(t,s)-interval '1 minute'),(8,'DUE',least(t,s)-interval '1 minute');
    INSERT INTO pg_temp.decision_radar_source_occurrences
    SELECT id,'DR_EQ_SPY_MA200_DISTANCE',vintage,'ETFIQ_COMPUTED',provider,
        ARRAY[vintage],'ETFIQ '||vintage::text,'GLOBAL',
        least(t,s)-interval '1 hour',least(t,s)-interval '1 hour',least(t,s)-interval '1 hour'
    FROM (SELECT i AS id,d-(i-8) AS vintage FROM generate_series(9,219) i
          UNION ALL SELECT 220,d+1) x;
    INSERT INTO pg_temp.etfiq_queue
    SELECT i,'DUE',least(t,s)-interval '1 minute' FROM generate_series(9,220) i;
    INSERT INTO pg_temp.etfiq_fetch_log
        (run_key,mode,status,slot_at,dispatched_at,requests,due_ids,original_due_ids)
    VALUES(k,'DUE','REQUESTED',t,t,jsonb_build_array(
        jsonb_build_object('kind','SPY','url',u,'request_id',101),
        jsonb_build_object('kind','VOO','url',v,'request_id',102)),
        ARRAY(SELECT occurrence_id FROM pg_temp.decision_radar_source_occurrences ORDER BY occurrence_id),NULL);
    outcome:=pg_temp.br_control_process_etfiq_batch_v1(k);
    IF outcome->>'status' IS DISTINCT FROM 'PENDING_HTTP'
        OR outcome->>'processed_pages' IS DISTINCT FROM '0'
        OR EXISTS(SELECT 1 FROM pg_temp.decision_radar_ingestion_receipts)
    THEN RAISE EXCEPTION 'P02_ROUTE_EMPTY_PENDING %',outcome; END IF;
    INSERT INTO pg_temp._http_response VALUES(101,200,false,NULL,t,html);
    BEGIN
        outcome:=pg_temp.br_control_process_etfiq_batch_v1(k);
        IF outcome->>'status' IS DISTINCT FROM 'PENDING_HTTP'
            OR outcome->>'processed_pages' IS DISTINCT FROM '1'
        THEN RAISE EXCEPTION 'P02_ROUTE_PROBE %',outcome; END IF;
        RAISE EXCEPTION 'P02_ROUTE_ROLLBACK_PROBE';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'P02_ROUTE_ROLLBACK_PROBE' THEN RAISE; END IF;
    END;
    IF EXISTS(SELECT 1 FROM pg_temp.br_bronze_capture_v1)
        OR EXISTS(SELECT 1 FROM pg_temp.br_bronze_retrieval_event_v1)
        OR EXISTS(SELECT 1 FROM pg_temp.market_observations)
        OR EXISTS(SELECT 1 FROM pg_temp.decision_radar_ingestion_receipts)
        OR EXISTS(SELECT 1 FROM pg_temp.br_control_execution_v1 WHERE state<>'REQUESTED')
    THEN RAISE EXCEPTION 'P02_ROUTE_ATOMIC'; END IF;
    outcome:=pg_temp.br_control_process_etfiq_batch_v1(k);
    IF outcome->>'status' IS DISTINCT FROM 'PENDING_HTTP'
        OR outcome->>'processed_pages' IS DISTINCT FROM '1'
        OR (SELECT count(*) FROM pg_temp.market_observations)<>1
        OR (SELECT count(*) FROM pg_temp.br_control_execution_v1 WHERE state='REQUESTED')<>1
        OR EXISTS(SELECT 1 FROM pg_temp.etfiq_fetch_log WHERE receipt_finalized_at IS NOT NULL)
    THEN RAISE EXCEPTION 'P02_ROUTE_PARTIAL_PENDING %',outcome; END IF;
    DELETE FROM pg_temp._http_response;
    outcome:=pg_temp.br_control_process_etfiq_batch_v1(k);
    IF outcome->>'status' IS DISTINCT FROM 'PENDING_HTTP'
        OR outcome->>'processed_pages' IS DISTINCT FROM '0'
        OR (SELECT count(*) FROM pg_temp.market_observations)<>1
    THEN RAISE EXCEPTION 'P02_ROUTE_PENDING_REPLAY'; END IF;
    INSERT INTO pg_temp._http_response VALUES(102,503,false,NULL,t,'synthetic unavailable');
    BEGIN
        outcome:=pg_temp.br_control_process_etfiq_batch_v1(k);
        IF outcome->>'status' IS DISTINCT FROM 'PARTIAL'
            OR outcome->>'failures' IS DISTINCT FROM '1'
        THEN RAISE EXCEPTION 'P02_ROUTE_FAILURE_PROBE %',outcome; END IF;
        RAISE EXCEPTION 'P02_ROUTE_FAILURE_ROLLBACK';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'P02_ROUTE_FAILURE_ROLLBACK' THEN RAISE; END IF;
    END;
    IF (SELECT count(*) FROM pg_temp.decision_radar_ingestion_receipts)<>1
        OR EXISTS(SELECT 1 FROM pg_temp.decision_radar_occurrence_attempts)
        OR EXISTS(SELECT 1 FROM pg_temp.etfiq_fetch_log WHERE receipt_finalized_at IS NOT NULL)
        OR (SELECT count(*) FROM pg_temp.br_control_execution_v1 WHERE state='REQUESTED')<>1
    THEN RAISE EXCEPTION 'P02_ROUTE_FAILURE_ATOMIC'; END IF;
    outcome:=pg_temp.br_control_process_etfiq_batch_v1(k);
    proof:=pg_temp.br_etfiq_batch_audit_v1(k,clock_timestamp());
    IF outcome->>'status' IS DISTINCT FROM 'PARTIAL'
        OR outcome->>'settlement_status' IS DISTINCT FROM 'FINALIZED'
        OR outcome->>'processed_pages' IS DISTINCT FROM '1'
        OR outcome->>'failures' IS DISTINCT FROM '1'
        OR outcome->>'original_count' IS DISTINCT FROM '214'
        OR outcome->>'receipts' IS DISTINCT FROM '2'
        OR outcome->>'archive_created' IS DISTINCT FROM 'false'
        OR proof->>'status' IS DISTINCT FROM 'OBSERVED_INTERNAL_EVIDENCE'
        OR (SELECT count(*) FROM pg_temp.etfiq_fetch_log l CROSS JOIN LATERAL
            jsonb_array_elements(l.page_results->'dispositions') z
            WHERE z->>'disposition'='DEFERRED_OTHER_VINTAGE')<>212
        OR (SELECT count(*) FROM pg_temp.market_observations)<>1
        OR NOT EXISTS(SELECT 1 FROM pg_temp.market_observations WHERE observation_date=d)
        OR NOT EXISTS(SELECT 1 FROM pg_temp.etfiq_fetch_log l
            WHERE l.page_results->'dispositions' @> '[{"occurrence_id":220,"disposition":"DEFERRED_OTHER_VINTAGE"}]')
        OR (SELECT count(*) FROM pg_temp.decision_radar_occurrence_queue_v1(clock_timestamp())
            WHERE status='DUE' AND occurrence_id BETWEEN 9 AND 220)<>212
        OR NOT EXISTS(SELECT 1 FROM pg_temp.market_observations WHERE observed_value=2.5)
        OR (SELECT count(*) FROM pg_temp.br_bronze_capture_v1)<>1
        OR (SELECT count(*) FROM pg_temp.br_bronze_retrieval_event_v1)<>1
        OR (SELECT count(*) FROM pg_temp.decision_radar_ingestion_receipts)<>2
        OR (SELECT count(*) FROM pg_temp.decision_radar_occurrence_attempts)<>1
        OR EXISTS(SELECT 1 FROM pg_temp.decision_radar_global_runs)
    THEN RAISE EXCEPTION 'P02_ROUTE_SETTLEMENT % %',outcome,proof; END IF;
    DELETE FROM pg_temp._http_response;
    outcome:=pg_temp.br_control_process_etfiq_batch_v1(k);
    IF outcome->>'status' IS DISTINCT FROM 'FINALIZED'
        OR outcome->>'replay' IS DISTINCT FROM 'true'
        OR (SELECT count(*) FROM pg_temp.decision_radar_ingestion_receipts)<>2
        OR (SELECT count(*) FROM pg_temp.decision_radar_occurrence_attempts)<>1
    THEN RAISE EXCEPTION 'P02_ROUTE_TERMINAL_REPLAY'; END IF;
    BEGIN
        UPDATE pg_temp.etfiq_fetch_log SET page_results=jsonb_set(page_results,
            '{dispositions,0,occurrence_id}','999999') WHERE run_key=k;
        PERFORM pg_temp.br_control_process_etfiq_batch_v1(k);
        RAISE EXCEPTION 'P02_ROUTE_FORGED_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_AUDIT_DISPOSITIONS' THEN RAISE; END IF;
    END;
    IF has_function_privilege('anon','pg_temp.br_control_process_etfiq_batch_v1(text)','EXECUTE')
        OR has_function_privilege('authenticated','pg_temp.br_control_process_etfiq_batch_v1(text)','EXECUTE')
        OR has_function_privilege('service_role','pg_temp.br_control_process_etfiq_batch_v1(text)','EXECUTE')
    THEN RAISE EXCEPTION 'P02_ROUTE_ACL'; END IF;
    RAISE NOTICE 'PASS: ETFIQ 214 mixed-vintage targets, exact Silver, deferred queue, audit and rollback';
END;
$test$;
