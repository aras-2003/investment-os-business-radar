-- Synthetic writer fixture. Actual legacy global input predicate is loaded separately.
DO $test$
DECLARE
    t timestamptz:=clock_timestamp()-interval '2 minutes';
    day date:=((clock_timestamp()-interval '2 minutes') AT TIME ZONE 'America/New_York')::date-1;
    url text:='https://etfiq.com/funds/spy/technical/';
    rows jsonb;
    targets jsonb;
    env jsonb;
    cap jsonb;
    result jsonb;
    id1 uuid:=gen_random_uuid();
    id2 uuid:=gen_random_uuid();
    id3 uuid:=gen_random_uuid();
    id4 uuid:=gen_random_uuid();
    old_retrieved timestamptz;
BEGIN
    rows:=jsonb_build_array(jsonb_build_object('code','DR_EQ_SPY_MA200_DISTANCE','date',day,'value',2.5,
        'source_url',url,'release_reference','ETFIQ '||day::text,'price_basis','DISTRIBUTION_ADJUSTED',
        'capture_method','automated_etfiq_display_metric_v1'));
    targets:=jsonb_build_array(jsonb_build_object('occurrence_id',7,'indicator_code','DR_EQ_SPY_MA200_DISTANCE',
        'source_date',day,'source_group','ETFIQ_COMPUTED','source_provider','ETFIQ computed metrics',
        'status','DUE','next_check_at',t-interval '2 minutes','expected_dates',jsonb_build_array(day)));
    INSERT INTO market_indicators VALUES('DR_EQ_SPY_MA200_DISTANCE',true,'PERCENT');
    INSERT INTO market_source_candidates VALUES(
        'DR_EQ_SPY_MA200_DISTANCE','ETFIQ computed metrics',url,'APPROVED',0);
    INSERT INTO decision_radar_source_occurrences VALUES(7,'ETFIQ_COMPUTED','DR_EQ_SPY_MA200_DISTANCE',
        'ETFIQ computed metrics',day,ARRAY[day],'ETFIQ '||day::text,'GLOBAL',
        t-interval '1 hour',t-interval '1 hour',t-interval '1 hour');
    INSERT INTO etfiq_test_queue VALUES(7,'DUE',t-interval '2 minutes');
    env:=pg_temp.br_bronze_etfiq_computed_capture_v1(url,repeat('a',64),rows);
    cap:=pg_temp.br_bronze_etfiq_store_computed_v1(env,t);
    INSERT INTO pg_temp.br_control_execution_v1(
        execution_id,request_id,transport_kind,state,requested_at,expires_at)
    VALUES (id1,901,'DIRECT_ETFIQ_PAGE','REQUESTED',t-interval '1 minute',t+interval '10 minutes'),
        (id2,902,'DIRECT_ETFIQ_PAGE','REQUESTED',t-interval '1 minute',t+interval '10 minutes'),
        (id3,903,'DIRECT_ETFIQ_PAGE','REQUESTED',t-interval '1 minute',t+interval '10 minutes'),
        (id4,904,'DIRECT_ETFIQ_PAGE','REQUESTED',t-interval '1 minute',t+interval '10 minutes');
    PERFORM pg_temp.br_bronze_record_retrieval_event_v1(id1,901,(cap->>'capture_id')::uuid,repeat('a',64),t);
    result:=pg_temp.br_silver_etfiq_write_event_v1(id1,targets);
    IF result->>'inserted'<>'1' OR result->>'saved'<>'1' THEN RAISE EXCEPTION 'TEST_FIRST %',result; END IF;
    SELECT retrieved_at INTO STRICT old_retrieved FROM market_observations;
    UPDATE etfiq_test_queue SET status='RESOLVED';
    result:=pg_temp.br_silver_etfiq_write_event_v1(id1,targets);
    IF result->>'status'<>'ALREADY_RECORDED' OR result->>'inserted'<>'0'
    THEN RAISE EXCEPTION 'TEST_REPLAY %',result; END IF;
    UPDATE etfiq_test_queue SET status='DUE';
    PERFORM pg_temp.br_bronze_record_retrieval_event_v1(
        id2,902,(cap->>'capture_id')::uuid,repeat('b',64),clock_timestamp());
    result:=pg_temp.br_silver_etfiq_write_event_v1(id2,targets);
    IF result->>'no_new'<>'1' OR result->>'inserted'<>'0' THEN RAISE EXCEPTION 'TEST_MATCH %',result; END IF;
    env:=pg_temp.br_bronze_etfiq_computed_capture_v1(url,repeat('c',64),jsonb_set(rows,'{0,value}','2.6'::jsonb));
    cap:=pg_temp.br_bronze_etfiq_store_computed_v1(env,clock_timestamp());
    PERFORM pg_temp.br_bronze_record_retrieval_event_v1(
        id3,903,(cap->>'capture_id')::uuid,repeat('c',64),clock_timestamp());
    BEGIN
        PERFORM pg_temp.br_silver_etfiq_write_event_v1(id3,targets);
        RAISE EXCEPTION 'TEST_CONFLICT_NOT_REJECTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_WRITE_EXISTING_CONFLICT' THEN RAISE; END IF;
    END;
    env:=pg_temp.br_bronze_etfiq_computed_capture_v1(url,repeat('d',64),rows);
    cap:=pg_temp.br_bronze_etfiq_store_computed_v1(env,clock_timestamp());
    PERFORM pg_temp.br_bronze_record_retrieval_event_v1(
        id4,904,(cap->>'capture_id')::uuid,repeat('d',64),clock_timestamp());
    UPDATE etfiq_test_fault SET omit_binding=true;
    BEGIN
        PERFORM pg_temp.br_silver_etfiq_write_event_v1(id4,targets);
        RAISE EXCEPTION 'TEST_UNBOUND_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_RECEIPT_BINDING' THEN RAISE; END IF;
    END;
    IF (SELECT count(*) FROM market_observations)<>1 OR (SELECT count(*) FROM decision_radar_ingestion_receipts)<>2
        OR (SELECT retrieved_at FROM market_observations) IS DISTINCT FROM old_retrieved
    THEN RAISE EXCEPTION 'TEST_COUNTS'; END IF;
END;
$test$;
SELECT count(*) AS facts,(SELECT count(*) FROM decision_radar_ingestion_receipts) AS receipts
FROM market_observations;
