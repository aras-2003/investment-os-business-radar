-- Synthetic terminal failure disposition regression, isolated transaction.
DO $test$
DECLARE
    t timestamptz:=statement_timestamp()-interval '12 minutes';
    a timestamptz:=statement_timestamp();
    d date:=(t AT TIME ZONE 'America/New_York')::date-1;
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    u text:='https://etfiq.com/markets/';
    e uuid:=gen_random_uuid();
    scope jsonb;
    result jsonb;
    x record;
BEGIN
    FOR x IN SELECT * FROM (VALUES
        (1,'DR_EQ_VOO_TR1W',d-1,'DUE',true),
        (2,'DR_EQ_VOO_TR1W',d,'RETRY_DUE',true),
        (3,'DR_EQ_VOO_TR1M',d,'RESOLVED',true),
        (4,'DR_EQ_VOO_TR3M',d,'DUE',false)
    ) v(id,code,day,status,enabled) LOOP
        INSERT INTO market_indicators VALUES(x.code,x.enabled) ON CONFLICT DO NOTHING;
        INSERT INTO market_source_candidates VALUES(x.code,'ETFIQ computed metrics','APPROVED',0,u)
        ON CONFLICT DO NOTHING;
        INSERT INTO decision_radar_source_occurrences VALUES(x.id,x.code,x.day,'ETFIQ_COMPUTED',
            'ETFIQ computed metrics',ARRAY[x.day],'ETFIQ '||x.day::text,'GLOBAL',
            t-interval '1 hour',t-interval '1 hour',t-interval '1 hour');
        INSERT INTO etfiq_queue VALUES(x.id,x.status,t-interval '1 hour');
    END LOOP;
    SELECT jsonb_agg(jsonb_build_object('occurrence_id',occurrence_id,
        'indicator_code',indicator_code,'source_date',source_date) ORDER BY occurrence_id)
    INTO scope FROM decision_radar_source_occurrences;
    INSERT INTO etfiq_fetch_log VALUES(k,'DUE','REQUESTED',t,t,
        jsonb_build_array(jsonb_build_object('kind','VOO','url',u,'request_id',101)),
        ARRAY[1,2,3,4]::bigint[],ARRAY[1,2,3,4]::bigint[]);
    -- Real adapter, no simulated HTTP response at all.
    UPDATE etfiq_fetch_log SET dispatched_at=a-interval '1 minute',slot_at=a-interval '1 minute';
    IF pg_temp.br_bronze_etfiq_prepare_response_v1(k,101)->>'status' IS DISTINCT FROM 'PENDING'
    THEN RAISE EXCEPTION 'TEST_FAILURE_PENDING'; END IF;
    UPDATE etfiq_fetch_log SET dispatched_at=t,slot_at=t;
    IF pg_temp.br_bronze_etfiq_prepare_response_v1(k,101)->>'status' IS DISTINCT FROM 'RESPONSE_EXPIRED'
        OR EXISTS(SELECT 1 FROM _http_response)
    THEN RAISE EXCEPTION 'TEST_FAILURE_EXPIRED'; END IF;
    INSERT INTO br_control_execution_v1 VALUES(e,'DIRECT_ETFIQ_PAGE','B.ETFIQ.VOO.001',
        'FAILED','RESPONSE_EXPIRED',t,t,t+interval '11 minutes',k,scope,101);
    result:=pg_temp.br_etfiq_failure_scope_v1(e,a);
    IF jsonb_array_length(result)<>4
        OR result#>>'{0,disposition}' IS DISTINCT FROM 'DEFERRED_OTHER_VINTAGE'
        OR result#>>'{1,disposition}' IS DISTINCT FROM 'SELECTED_FAILURE'
        OR result#>>'{1,reason}' IS DISTINCT FROM 'SOURCE_UNAVAILABLE'
        OR result#>>'{2,disposition}' IS DISTINCT FROM 'NOT_CURRENTLY_DUE'
        OR result#>>'{3,disposition}' IS DISTINCT FROM 'AUTHORIZATION_UNAVAILABLE'
        OR result IS DISTINCT FROM pg_temp.br_etfiq_failure_scope_v1(e,a)
    THEN RAISE EXCEPTION 'ETFIQ_FAILURE_SCOPE_PARITY'; END IF;
    UPDATE br_control_execution_v1 SET reason='ADAPTER_REJECTED';
    IF pg_temp.br_etfiq_failure_scope_v1(e,a)#>>'{1,reason}' IS DISTINCT FROM 'INVALID_SCHEMA'
    THEN RAISE EXCEPTION 'ETFIQ_FAILURE_SCHEMA_REASON'; END IF;
    UPDATE br_control_execution_v1 SET reason='RESPONSE_INVALID';
    IF pg_temp.br_etfiq_failure_scope_v1(e,a)#>>'{1,reason}' IS DISTINCT FROM 'SOURCE_UNAVAILABLE'
    THEN RAISE EXCEPTION 'ETFIQ_FAILURE_INVALID_REASON'; END IF;
    INSERT INTO br_bronze_retrieval_event_v1 VALUES(e);
    BEGIN
        PERFORM pg_temp.br_etfiq_failure_scope_v1(e,a);
        RAISE EXCEPTION 'TEST_FAILURE_EVENT_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_FAILURE_EXECUTION' THEN RAISE; END IF;
    END;
    DELETE FROM br_bronze_retrieval_event_v1;
    UPDATE etfiq_fetch_log SET original_due_ids=ARRAY[1,2,3,5]::bigint[],
        due_ids=ARRAY[1,2,3,5]::bigint[];
    BEGIN
        PERFORM pg_temp.br_etfiq_failure_scope_v1(e,a);
        RAISE EXCEPTION 'TEST_FAILURE_SCOPE_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_FAILURE_SCOPE' THEN RAISE; END IF;
    END;
    IF has_function_privilege('service_role','pg_temp.br_etfiq_failure_scope_v1(uuid,timestamptz)','EXECUTE')
    THEN RAISE EXCEPTION 'ETFIQ_FAILURE_ACL'; END IF;
END;
$test$;
