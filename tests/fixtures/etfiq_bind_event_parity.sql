-- Synthetic event-aware Silver test; all times and transport identities are test-only.
DO $test$
DECLARE
    t timestamptz := clock_timestamp()-interval '2 minutes';
    day date := ((clock_timestamp()-interval '2 minutes') AT TIME ZONE 'America/New_York')::date-1;
    url text := 'https://etfiq.com/funds/spy/technical/';
    rows jsonb;
    env jsonb;
    saved jsonb;
    targets jsonb;
    result jsonb;
    id1 uuid := gen_random_uuid();
    id2 uuid := gen_random_uuid();
    cid uuid;
    rejected boolean;
    stamp timestamptz;
BEGIN
    rows:=jsonb_build_array(jsonb_build_object(
        'code','DR_EQ_SPY_MA200_DISTANCE','date',day,'value',2.5,'source_url',url,
        'release_reference','ETFIQ '||day::text,'price_basis','DISTRIBUTION_ADJUSTED',
        'capture_method','automated_etfiq_display_metric_v1'));
    env:=investment_os_internal.br_bronze_etfiq_computed_capture_v1(url,repeat('a',64),rows);
    saved:=investment_os_internal.br_bronze_etfiq_store_computed_v1(env,t);
    cid:=(saved->>'capture_id')::uuid;
    INSERT INTO investment_os_internal.br_control_execution_v1(
        execution_id,request_id,transport_kind,state,requested_at,expires_at
    ) VALUES
        (id1,901,'DIRECT_ETFIQ_PAGE','REQUESTED',t-interval '1 second',t+interval '10 minutes'),
        (id2,902,'DIRECT_ETFIQ_PAGE','REQUESTED',t-interval '1 second',t+interval '10 minutes');
    PERFORM investment_os_internal.br_bronze_record_retrieval_event_v1(id1,901,cid,repeat('a',64),t);
    PERFORM investment_os_internal.br_bronze_record_retrieval_event_v1(
        id2,902,cid,repeat('b',64),t+interval '1 second');
    targets:=jsonb_build_array(jsonb_build_object(
        'occurrence_id',7,'indicator_code','DR_EQ_SPY_MA200_DISTANCE','source_date',day,
        'source_group','ETFIQ_COMPUTED','source_provider','ETFIQ computed metrics',
        'status','DUE','next_check_at',t-interval '1 second','expected_dates',jsonb_build_array(day)));
    stamp:=clock_timestamp();
    result:=investment_os_internal.br_silver_etfiq_bind_event_v1(id2,stamp,targets);
    IF jsonb_array_length(result)<>1 OR result->0->>'status' IS DISTINCT FROM 'EXACT_VINTAGE'
        OR result->0->>'occurrence_id' IS DISTINCT FROM '7'
        OR result->0->'lineage'->>'request_id' IS DISTINCT FROM '902'
        OR result->0->'lineage'->>'response_sha256' IS DISTINCT FROM repeat('b',64)
        OR result->0->'lineage'->>'capture_id' IS DISTINCT FROM cid::text
        OR result->0->'lineage'->>'retrieved_at_utc' IS DISTINCT FROM
            to_jsonb((t+interval '1 second') AT TIME ZONE 'UTC')#>>'{}'
        OR result IS DISTINCT FROM investment_os_internal.br_silver_etfiq_bind_event_v1(id2,stamp,targets)
    THEN RAISE EXCEPTION 'ETFIQ_EVENT_BIND_PARITY'; END IF;
    BEGIN
        PERFORM investment_os_internal.br_silver_etfiq_bind_event_v1(id2,t,targets);
        RAISE EXCEPTION 'ETFIQ_EVENT_PIT_ACCEPTED';
    EXCEPTION WHEN no_data_found THEN NULL; END;
    UPDATE investment_os_internal.br_control_execution_v1 SET state='FAILED',reason='ADAPTER_REJECTED'
    WHERE execution_id=id2;
    BEGIN
        PERFORM investment_os_internal.br_silver_etfiq_bind_event_v1(id2,stamp,targets);
        RAISE EXCEPTION 'ETFIQ_EVENT_FAILED_ACCEPTED';
    EXCEPTION WHEN no_data_found THEN NULL; END;
    IF has_function_privilege('anon',
        'investment_os_internal.br_silver_etfiq_bind_event_v1(uuid,timestamptz,jsonb)','EXECUTE')
        OR has_function_privilege('authenticated',
        'investment_os_internal.br_silver_etfiq_bind_event_v1(uuid,timestamptz,jsonb)','EXECUTE')
        OR has_function_privilege('service_role',
        'investment_os_internal.br_silver_etfiq_bind_event_v1(uuid,timestamptz,jsonb)','EXECUTE')
    THEN RAISE EXCEPTION 'ETFIQ_EVENT_BIND_ACL'; END IF;
END;
$test$;
