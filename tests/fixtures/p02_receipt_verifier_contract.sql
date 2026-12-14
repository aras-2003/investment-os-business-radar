-- Test-only receipt contract, includes exact fact, existing fact and failed target.
DO $test$
DECLARE
    e uuid:='00000000-0000-4000-8000-000000000001';
    t timestamptz:='2024-01-15T12:00:00Z';
    b jsonb;
    c jsonb;
    d jsonb;
    p jsonb;
    j jsonb;
    all_bound jsonb;
    status_value text;
    oid bigint;
    matched bigint;
    scenario record;
    checked int:=0;
BEGIN
    b:='{"indicator_code":"DR_EQ_SECTOR_ENERGY_FLOW1M","occurrence_id":1,
        "expected_date":"2024-01-12","observed_date":null,"status":"INVALID_SCHEMA","projection":null,
        "lineage":{"capture_id":"00000000-0000-4000-8000-000000000002","request_id":101,
        "response_sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "source_url":"https://etfiq.com/markets/sectors/"}}';
    p:='{"indicator_code":"DR_EQ_SECTOR_ENERGY_TR1W","observation_date":"2024-01-12",
        "observed_value":2.5,"source_provider":"ETFIQ computed metrics","source_series_code":"ENERGY",
        "source_url":"https://etfiq.com/markets/sectors/","metadata":{"x":1}}';
    c:=b||jsonb_build_object('indicator_code',p->>'indicator_code','occurrence_id',2,
        'status','EXACT_VINTAGE','observed_date','2024-01-12','projection',p);
    p:=jsonb_set(p,'{indicator_code}','"DR_EQ_SECTOR_ENERGY_TR1M"');
    d:=c||jsonb_build_object('indicator_code',p->>'indicator_code','occurrence_id',3,'projection',p);
    all_bound:=jsonb_build_array(b,c,d);
    FOREACH j IN ARRAY ARRAY[c,d] LOOP
        p:=j->'projection'; oid:=(j->>'occurrence_id')::bigint;
        INSERT INTO market_observations VALUES(oid,p->>'indicator_code',(p->>'observation_date')::date,
            (p->>'observed_value')::numeric,p->>'source_provider',p->>'source_url',p->>'source_series_code',
            NULL,CASE WHEN oid=2 THEN t ELSE t-interval '1 minute' END,'VERIFIED',p->'metadata');
        INSERT INTO p02_valid_input VALUES(oid,t);
    END LOOP;
    FOREACH j IN ARRAY ARRAY[b,c,d] LOOP
        oid:=(j->>'occurrence_id')::bigint;
        status_value:=CASE oid WHEN 1 THEN 'FAILED' WHEN 2 THEN 'SAVED_VERIFIED' ELSE 'NO_NEW_DATA' END;
        matched:=CASE WHEN oid=3 THEN oid END;
        INSERT INTO decision_radar_ingestion_receipts VALUES(gen_random_uuid(),'AUTO-ETFIQ-PAGE-'||e,
            j->>'indicator_code','ETFIQ computed metrics',j#>>'{lineage,source_url}',t+interval '1 second',
            '{}',CASE WHEN oid=2 THEN ARRAY[oid] ELSE '{}'::bigint[] END,status_value,
            pg_temp.br_silver_etfiq_receipt_notes_v1(e,j,matched)||jsonb_build_object(
            'provenance_kind','AUTOMATED_WORKER_BOUND','worker_evidence',jsonb_build_object(
            'execution_id',e,'registered_scope_ids',jsonb_build_array(oid),
            'capture_id',j#>'{lineage,capture_id}','request_id',j#>'{lineage,request_id}',
            'response_sha256',j#>'{lineage,response_sha256}')));
    END LOOP;
    PERFORM pg_temp.br_silver_etfiq_verify_receipts_v1(e,all_bound,t,t+interval '1 second');
    PERFORM pg_temp.br_silver_etfiq_verify_receipts_v1(e,jsonb_build_array(d,c,b),t,t+interval '2 seconds');
    FOR scenario IN SELECT * FROM (VALUES
        (NULL::uuid,all_bound,t,t+interval '2 seconds','ETFIQ_RECEIPT_INPUT'),
        (e,NULL::jsonb,t,t+interval '2 seconds','ETFIQ_RECEIPT_INPUT'),
        (e,'{}'::jsonb,t,t+interval '2 seconds','ETFIQ_RECEIPT_INPUT'),
        (e,all_bound,NULL::timestamptz,t+interval '2 seconds','ETFIQ_RECEIPT_INPUT'),
        (e,all_bound,t,NULL::timestamptz,'ETFIQ_RECEIPT_INPUT'),
        (e,all_bound,'-infinity'::timestamptz,t+interval '2 seconds','ETFIQ_RECEIPT_INPUT'),
        (e,all_bound,t,'infinity'::timestamptz,'ETFIQ_RECEIPT_INPUT'),
        (e,all_bound,t,t-interval '1 microsecond','ETFIQ_RECEIPT_INPUT'),
        (e,'[]'::jsonb,t,t+interval '2 seconds','ETFIQ_RECEIPT_COUNT'),
        (e,jsonb_build_array(b,c),t,t+interval '2 seconds','ETFIQ_RECEIPT_COUNT'),
        (e,jsonb_build_array(b,c,b),t,t+interval '2 seconds','ETFIQ_RECEIPT_TARGET'),
        (e,jsonb_build_array(b,c,jsonb_set(d,'{occurrence_id}','2')),t,t+interval '2 seconds',
            'ETFIQ_RECEIPT_TARGET'),
        (e,jsonb_build_array(b,c,jsonb_set(d,'{status}','"OTHER"')),t,t+interval '2 seconds',
            'ETFIQ_RECEIPT_TARGET'),
        (e,jsonb_build_array(b,c,d #- '{lineage,response_sha256}'),t,t+interval '2 seconds',
            'ETFIQ_RECEIPT_TARGET'),
        (e,jsonb_build_array(b,c,d-'projection'),t,t+interval '2 seconds','ETFIQ_RECEIPT_TARGET'),
        (e,all_bound,t,t+interval '999999 microseconds','ETFIQ_RECEIPT_BINDING'),
        (e,jsonb_build_array(b,c,jsonb_set(d,'{projection,observed_value}','9')),t,t+interval '2 seconds',
            'ETFIQ_RECEIPT_BINDING')
    ) v(execution_id,bound,event_at,as_of,expected) LOOP
        BEGIN
            PERFORM pg_temp.br_silver_etfiq_verify_receipts_v1(
                scenario.execution_id,scenario.bound,scenario.event_at,scenario.as_of);
            RAISE EXCEPTION 'TEST_UNEXPECTED_SUCCESS';
        EXCEPTION WHEN raise_exception THEN
            IF SQLERRM<>scenario.expected THEN RAISE; END IF;
        END;
        checked:=checked+1;
    END LOOP;
    BEGIN
        UPDATE decision_radar_ingestion_receipts
        SET notes=jsonb_set(notes,'{worker_evidence,request_id}','999') WHERE status='FAILED';
        PERFORM pg_temp.br_silver_etfiq_verify_receipts_v1(e,all_bound,t,t+interval '2 seconds');
        RAISE EXCEPTION 'TEST_FORGED_PROOF_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_RECEIPT_BINDING' THEN RAISE; END IF;
    END;
    BEGIN
        DELETE FROM p02_valid_input WHERE observation_id=3;
        PERFORM pg_temp.br_silver_etfiq_verify_receipts_v1(e,all_bound,t,t+interval '2 seconds');
        RAISE EXCEPTION 'TEST_UNAUTHORIZED_FACT_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_RECEIPT_BINDING' THEN RAISE; END IF;
    END;
    PERFORM pg_temp.br_silver_etfiq_verify_receipts_v1(e,all_bound,t,t+interval '2 seconds');
    IF checked<>17 OR (SELECT count(*) FROM decision_radar_ingestion_receipts)<>3
        OR (SELECT count(*) FROM p02_valid_input)<>2
        OR has_function_privilege('service_role',
            'pg_temp.br_silver_etfiq_verify_receipts_v1(uuid,jsonb,timestamptz,timestamptz)','EXECUTE')
        OR has_function_privilege('anon',
            'pg_temp.br_silver_etfiq_verify_receipts_v1(uuid,jsonb,timestamptz,timestamptz)','EXECUTE')
        OR has_function_privilege('authenticated',
            'pg_temp.br_silver_etfiq_verify_receipts_v1(uuid,jsonb,timestamptz,timestamptz)','EXECUTE')
    THEN RAISE EXCEPTION 'ETFIQ_VERIFY_FINAL'; END IF;
END;
$test$;
