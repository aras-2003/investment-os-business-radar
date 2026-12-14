-- Focused trigger-only proof. No writer, HTTP, actual queue/Gold or installed route claim.
CREATE TRIGGER p02_page_receipt_test BEFORE INSERT ON decision_radar_ingestion_receipts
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
    id bigint;
    n jsonb;
    scenario record;
    checked int:=0;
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
        jsonb_build_array(jsonb_build_object('kind','VOO','url',u,'request_id',995701)));
    env:=investment_os_internal.br_bronze_etfiq_computed_capture_v1(u,h,rows);
    INSERT INTO investment_os_internal.br_bronze_capture_v1(
        capture_id,source_profile,source_url,retrieved_at,recorded_at,media_type,parser_version,body)
    VALUES(c,'ETFIQ_COMPUTED_PAGE_V1',u,t,t,'application/vnd.br.etfiq-computed+json','1.0.0',
        convert_to((env-ARRAY['response_sha256','response_hash_basis'])::text,'UTF8'));
    INSERT INTO investment_os_internal.br_control_execution_v1(
        execution_id,process_id,slot_at,request_id,transport_kind,response_role,
        requested_at,expires_at,etfiq_dispatch_key,etfiq_scope)
    VALUES(e,'B.ETFIQ.VOO.001',t,995701,'DIRECT_ETFIQ_PAGE','PAGE',t,t+interval '10 minutes',k,scope);
    INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1(
        execution_id,capture_id,control_request_id,response_sha256,response_hash_basis,retrieved_at,recorded_at)
    VALUES(e,c,995701,h,'DECODED_HTTP_TEXT_UTF8',t,t);
    bound:=investment_os_internal.br_silver_etfiq_bind_event_v1(e,clock_timestamp(),targets);
    IF jsonb_array_length(bound)<>3 THEN RAISE EXCEPTION 'TEST_BOUND_COUNT'; END IF;
    FOR j IN SELECT value FROM jsonb_array_elements(bound) WHERE value->>'status'='EXACT_VINTAGE' LOOP
        p:=j->'projection'; id:=(j->>'occurrence_id')::bigint;
        INSERT INTO market_observations VALUES(id,p->>'indicator_code',(p->>'observation_date')::date,
            (p->>'observed_value')::numeric,v,u,p->>'source_series_code',NULL,
            CASE id WHEN 1 THEN t ELSE t-interval '1 minute' END,'VERIFIED',p->'metadata');
    END LOOP;
    INSERT INTO p02_valid_prior VALUES(2,t);
    SELECT value INTO STRICT j FROM jsonb_array_elements(bound) WHERE value->>'occurrence_id'='1';
    n:=pg_temp.br_silver_etfiq_receipt_notes_v1(e,j,NULL);
    FOR scenario IN SELECT * FROM (VALUES
        ('FAILED','{}'::bigint[],n,'ETFIQ_PAGE_RECEIPT_FACT_SCOPE'),
        ('SAVED_VERIFIED',ARRAY[1]::bigint[],n||'{"extra":true}'::jsonb,'ETFIQ_PAGE_RECEIPT_NOTES'),
        ('SAVED_VERIFIED',ARRAY[2]::bigint[],n,'ETFIQ_PAGE_RECEIPT_TIME')
    ) x(status,ids,notes,expected) LOOP
        BEGIN
            INSERT INTO decision_radar_ingestion_receipts(
                run_key,indicator_code,source_provider,source_url,status,scoped_fact_ids,observation_ids,notes)
            VALUES('AUTO-ETFIQ-PAGE-'||e,j->>'indicator_code',v,u,scenario.status,'{}',scenario.ids,scenario.notes);
            RAISE EXCEPTION 'TEST_INVALID_RECEIPT_ACCEPTED';
        EXCEPTION WHEN raise_exception THEN
            IF SQLERRM<>scenario.expected THEN RAISE; END IF;
        END;
        checked:=checked+1;
    END LOOP;
    BEGIN
        UPDATE market_source_candidates SET automation_status='REVOKED' WHERE indicator_code=j->>'indicator_code';
        INSERT INTO decision_radar_ingestion_receipts(
            run_key,indicator_code,source_provider,source_url,status,scoped_fact_ids,observation_ids,notes)
        VALUES('AUTO-ETFIQ-PAGE-'||e,j->>'indicator_code',v,u,'SAVED_VERIFIED','{}',ARRAY[1],n);
        RAISE EXCEPTION 'TEST_REVOKED_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_PAGE_RECEIPT_SCOPE' THEN RAISE; END IF;
    END;
    FOR j IN SELECT value FROM jsonb_array_elements(bound) LOOP
        id:=(j->>'occurrence_id')::bigint;
        INSERT INTO decision_radar_ingestion_receipts(
            run_key,indicator_code,source_provider,source_url,status,scoped_fact_ids,observation_ids,notes)
        VALUES('AUTO-ETFIQ-PAGE-'||e,j->>'indicator_code',v,u,
            CASE id WHEN 1 THEN 'SAVED_VERIFIED' WHEN 2 THEN 'NO_NEW_DATA' ELSE 'FAILED' END,
            '{}',CASE id WHEN 1 THEN ARRAY[id] ELSE '{}'::bigint[] END,
            pg_temp.br_silver_etfiq_receipt_notes_v1(e,j,CASE id WHEN 2 THEN id END));
    END LOOP;
    IF checked<>3 OR (SELECT count(*) FROM decision_radar_ingestion_receipts)<>3
        OR EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts WHERE
            notes->>'provenance_kind' IS DISTINCT FROM 'AUTOMATED_WORKER_BOUND'
            OR notes#>>'{worker_evidence,execution_id}' IS DISTINCT FROM e::text
            OR notes#>>'{worker_evidence,capture_id}' IS DISTINCT FROM c::text
            OR notes#>>'{worker_evidence,request_id}' IS DISTINCT FROM '995701'
            OR notes#>>'{worker_evidence,response_sha256}' IS DISTINCT FROM h
            OR notes#>'{worker_evidence,dispatch_scope_ids}' IS DISTINCT FROM '[1,2,3]'::jsonb
            OR notes#>'{worker_evidence,registered_scope_ids}' IS DISTINCT FROM notes->'target_occurrence_ids')
        OR (SELECT count(*) FROM decision_radar_ingestion_receipts WHERE status='FAILED'
            AND notes->>'reason'='STALE_VINTAGE')<>1
        OR (SELECT count(*) FROM market_observations)<>2
        OR has_function_privilege('service_role','pg_temp.br_etfiq_bind_page_receipt_v1()','EXECUTE')
        OR has_function_privilege('anon','pg_temp.br_etfiq_bind_page_receipt_v1()','EXECUTE')
        OR has_function_privilege('authenticated','pg_temp.br_etfiq_bind_page_receipt_v1()','EXECUTE')
    THEN RAISE EXCEPTION 'TEST_PAGE_RECEIPT_FINAL'; END IF;
    DELETE FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=e;
    DELETE FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=e;
    DELETE FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=c;
END;
$test$;
DROP TRIGGER p02_page_receipt_test ON decision_radar_ingestion_receipts;
