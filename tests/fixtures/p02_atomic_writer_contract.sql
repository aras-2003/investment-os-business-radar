-- Writer composition on admitted event/trigger/verifier; synthetic application relations only.
CREATE TRIGGER p02_writer_receipt_test BEFORE INSERT ON decision_radar_ingestion_receipts
FOR EACH ROW EXECUTE FUNCTION pg_temp.br_etfiq_bind_page_receipt_v1();
DO $test$
DECLARE
    t timestamptz:=clock_timestamp()-interval '2 minutes';
    d date:=(t AT TIME ZONE 'America/New_York')::date-2;
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    u text:='https://etfiq.com/markets/';
    v text:='ETFIQ computed metrics';
    e uuid:=gen_random_uuid();
    c uuid:=gen_random_uuid();
    h text:=repeat('b',64);
    rows jsonb;
    scope jsonb;
    targets jsonb;
    env jsonb;
    bound jsonb;
    j jsonb;
    p jsonb;
    outcome jsonb;
    previous jsonb;
BEGIN
    SELECT jsonb_agg(jsonb_build_object('code','DR_EQ_VOO_TR'||w,'date',d,'value',2.5,
        'source_url',u,'release_reference','ETFIQ '||d::text,
        'capture_method','automated_etfiq_display_metric_v1','window_start',d-days))
    INTO rows FROM (VALUES('1W',7),('1M',30),('3M',90)) s(w,days);
    INSERT INTO market_indicators SELECT 'DR_EQ_VOO_TR'||w,true FROM unnest(ARRAY['1W','1M','3M']) w;
    INSERT INTO market_source_candidates SELECT indicator_code,v,u,'APPROVED',0 FROM market_indicators;
    INSERT INTO decision_radar_source_occurrences
    SELECT x.n,x.code,v,'ETFIQ_COMPUTED',x.day,ARRAY[x.day],'ETFIQ '||x.day::text,'GLOBAL',
        t-interval '1 hour',t-interval '1 hour',t-interval '1 hour'
    FROM (VALUES(1,'DR_EQ_VOO_TR1W',d),(2,'DR_EQ_VOO_TR1M',d),(3,'DR_EQ_VOO_TR3M',d+1)) x(n,code,day);
    INSERT INTO p02_receipt_queue SELECT occurrence_id,'DUE',t-interval '1 minute'
    FROM decision_radar_source_occurrences;
    SELECT jsonb_agg(jsonb_build_object('occurrence_id',occurrence_id,'indicator_code',indicator_code,
        'source_date',source_date) ORDER BY occurrence_id) INTO scope FROM decision_radar_source_occurrences;
    SELECT jsonb_agg(s||jsonb_build_object('source_group','ETFIQ_COMPUTED','source_provider',v,
        'expected_dates',jsonb_build_array(s->>'source_date'),'status','DUE','next_check_at',t-interval '1 minute'))
    INTO targets FROM jsonb_array_elements(scope) s;
    INSERT INTO etfiq_fetch_log VALUES(k,t,t,'DUE','REQUESTED',ARRAY[1,2,3],ARRAY[1,2,3],
        jsonb_build_array(jsonb_build_object('kind','VOO','url',u,'request_id',995801)));
    env:=investment_os_internal.br_bronze_etfiq_computed_capture_v1(u,h,rows);
    INSERT INTO investment_os_internal.br_bronze_capture_v1(
        capture_id,source_profile,source_url,retrieved_at,recorded_at,media_type,parser_version,body)
    VALUES(c,'ETFIQ_COMPUTED_PAGE_V1',u,t,t,'application/vnd.br.etfiq-computed+json','1.0.0',
        convert_to((env-ARRAY['response_sha256','response_hash_basis'])::text,'UTF8'));
    INSERT INTO investment_os_internal.br_control_execution_v1(
        execution_id,process_id,slot_at,request_id,transport_kind,response_role,
        requested_at,expires_at,etfiq_dispatch_key,etfiq_scope)
    VALUES(e,'B.ETFIQ.VOO.001',t,995801,'DIRECT_ETFIQ_PAGE','PAGE',t,t+interval '10 minutes',k,scope);
    INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1(
        execution_id,capture_id,control_request_id,response_sha256,response_hash_basis,retrieved_at,recorded_at)
    VALUES(e,c,995801,h,'DECODED_HTTP_TEXT_UTF8',t,t);
    bound:=investment_os_internal.br_silver_etfiq_bind_event_v1(e,clock_timestamp(),targets);
    IF jsonb_array_length(bound)<>3 THEN RAISE EXCEPTION 'TEST_BOUND_COUNT'; END IF;
    SELECT value INTO STRICT j FROM jsonb_array_elements(bound) WHERE value->>'occurrence_id'='2';
    p:=j->'projection';
    INSERT INTO market_observations(observation_id,indicator_code,observation_date,observed_value,
        source_provider,source_url,source_series_code,published_at,retrieved_at,quality_status,
        metadata,revision_number,quality_notes)
    VALUES(2,p->>'indicator_code',(p->>'observation_date')::date,(p->>'observed_value')::numeric,
        v,u,p->>'source_series_code',NULL,t-interval '1 minute','VERIFIED',p->'metadata',1,'synthetic prior');
    INSERT INTO p02_valid_prior VALUES(2,t);
    BEGIN
        UPDATE market_source_candidates SET automation_status='REVOKED' WHERE indicator_code='DR_EQ_VOO_TR1W';
        PERFORM pg_temp.br_silver_etfiq_write_event_v1(e,targets);
        RAISE EXCEPTION 'TEST_REVOKED_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_WRITE_AUTHORITY' THEN RAISE; END IF;
    END;
    BEGIN
        UPDATE market_observations SET observed_value=999 WHERE observation_id=2;
        PERFORM pg_temp.br_silver_etfiq_write_event_v1(e,targets);
        RAISE EXCEPTION 'TEST_CONFLICT_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_WRITE_EXISTING_CONFLICT' THEN RAISE; END IF;
    END;
    BEGIN
        ALTER TABLE decision_radar_ingestion_receipts DISABLE TRIGGER p02_writer_receipt_test;
        PERFORM pg_temp.br_silver_etfiq_write_event_v1(e,targets);
        RAISE EXCEPTION 'TEST_UNBOUND_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_RECEIPT_BINDING' THEN RAISE; END IF;
    END;
    BEGIN
        outcome:=pg_temp.br_silver_etfiq_write_event_v1(e,targets);
        IF outcome IS DISTINCT FROM
            '{"status":"RECORDED","inserted":1,"receipts":3,"saved":1,"no_new":1,"failed":1}'::jsonb
        THEN RAISE EXCEPTION 'TEST_WRITER_COUNTS %',outcome; END IF;
        RAISE EXCEPTION 'TEST_INJECTED_ROLLBACK';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'TEST_INJECTED_ROLLBACK' THEN RAISE; END IF;
    END;
    IF (SELECT count(*) FROM market_observations)<>1
        OR EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts)
    THEN RAISE EXCEPTION 'TEST_ROLLBACK_RESIDUE'; END IF;
    outcome:=pg_temp.br_silver_etfiq_write_event_v1(e,targets);
    IF outcome IS DISTINCT FROM '{"status":"RECORDED","inserted":1,"receipts":3,"saved":1,"no_new":1,"failed":1}'::jsonb
        OR (SELECT count(*) FROM market_observations)<>2
        OR (SELECT count(*) FROM decision_radar_ingestion_receipts)<>3
    THEN RAISE EXCEPTION 'TEST_WRITER_PUBLICATION %',outcome; END IF;
    SELECT jsonb_agg(to_jsonb(r) ORDER BY indicator_code) INTO previous FROM decision_radar_ingestion_receipts r;
    BEGIN
        DELETE FROM decision_radar_ingestion_receipts WHERE status='FAILED';
        PERFORM pg_temp.br_silver_etfiq_write_event_v1(e,targets);
        RAISE EXCEPTION 'TEST_PARTIAL_REPLAY_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_WRITE_PARTIAL_REPLAY' THEN RAISE; END IF;
    END;
    UPDATE investment_os_internal.br_control_execution_v1
        SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=c WHERE execution_id=e;
    outcome:=pg_temp.br_silver_etfiq_write_event_v1(e,targets);
    IF outcome IS DISTINCT FROM
            '{"status":"ALREADY_RECORDED","inserted":0,"receipts":3,"saved":1,"no_new":1,"failed":1}'::jsonb
        OR (SELECT jsonb_agg(to_jsonb(r) ORDER BY indicator_code) FROM decision_radar_ingestion_receipts r)
            IS DISTINCT FROM previous
        OR (SELECT count(*) FROM market_observations)<>2
        OR has_function_privilege('service_role','pg_temp.br_silver_etfiq_write_event_v1(uuid,jsonb)','EXECUTE')
        OR has_function_privilege('anon','pg_temp.br_silver_etfiq_write_event_v1(uuid,jsonb)','EXECUTE')
        OR has_function_privilege('authenticated','pg_temp.br_silver_etfiq_write_event_v1(uuid,jsonb)','EXECUTE')
    THEN RAISE EXCEPTION 'TEST_WRITER_REPLAY_ACL %',outcome; END IF;
    DELETE FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=e;
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=e;
    DELETE FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=c;
END;
$test$;
DROP TRIGGER p02_writer_receipt_test ON decision_radar_ingestion_receipts;
