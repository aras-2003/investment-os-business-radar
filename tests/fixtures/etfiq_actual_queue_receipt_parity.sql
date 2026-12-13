-- Actual queue and Gold predicate rebound on isolated synthetic data, no actual source request.
DO $test$
DECLARE
    t timestamptz:=clock_timestamp()-interval '2 minutes';
    d date:=(t AT TIME ZONE 'America/New_York')::date-1;
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    u text:='https://etfiq.com/markets/';
    e uuid;
    c jsonb;
    rows jsonb;
    targets jsonb;
    outcome jsonb;
    previous jsonb;
    n int;
BEGIN
    INSERT INTO market_indicators SELECT 'DR_EQ_VOO_TR'||w,true,'PERCENT' FROM unnest(ARRAY['1W','1M','3M']) w;
    INSERT INTO market_source_candidates SELECT indicator_code,'ETFIQ computed metrics',u,'APPROVED',0 FROM
        market_indicators;
    INSERT INTO decision_radar_source_occurrences
    SELECT row_number() OVER(ORDER BY indicator_code),'ETFIQ_COMPUTED',indicator_code,'ETFIQ computed metrics',
        d,ARRAY[d],'ETFIQ '||d::text,'GLOBAL',t-interval '1 hour',t-interval '1 hour',t-interval '1 hour'
    FROM market_indicators;
    INSERT INTO etfiq_fetch_log VALUES(k,'DUE','REQUESTED',t,t,
        jsonb_build_array(jsonb_build_object('kind','VOO','url',u,'request_id',101)),ARRAY[1,2,3]::bigint[],ARRAY[1,2,
            3]::bigint[]);
    INSERT INTO pg_temp.br_control_execution_v1(process_id,slot_at,request_id,requested_at,expires_at,
        transport_kind,response_role,etfiq_dispatch_key,etfiq_scope)
    SELECT 'B.ETFIQ.VOO.001',t,101,t,t+interval '10 minutes','DIRECT_ETFIQ_PAGE','PAGE',k,
        jsonb_agg(jsonb_build_object('occurrence_id',occurrence_id,'indicator_code',indicator_code,'source_date',
            source_date)
            ORDER BY occurrence_id) FROM decision_radar_source_occurrences RETURNING execution_id INTO e;
    SELECT jsonb_agg(jsonb_build_object('code','DR_EQ_VOO_TR'||w,'date',d,'value',2.5,'source_url',u,
        'release_reference','ETFIQ '||d::text,'capture_method','automated_etfiq_display_metric_v1',
        'window_start',d-days)) INTO rows FROM (VALUES('1W',7),('1M',30),('3M',90)) s(w,days);
    SELECT jsonb_agg(jsonb_build_object('occurrence_id',q.occurrence_id,'indicator_code',q.indicator_code,
        'source_date',q.source_date,'source_group',q.source_group,'source_provider',q.source_provider,
        'status',q.status,'next_check_at',q.next_check_at,'expected_dates',q.expected_dates)
        ORDER BY q.occurrence_id) INTO targets FROM pg_temp.decision_radar_occurrence_queue_v1(clock_timestamp()) q;
    IF jsonb_array_length(targets)<>3 OR EXISTS(SELECT 1 FROM jsonb_array_elements(targets) x WHERE x->>'status'<>'DUE')
    THEN RAISE EXCEPTION 'ETFIQ_REAL_QUEUE_BEFORE'; END IF;
    c:=pg_temp.br_bronze_etfiq_store_computed_v1(pg_temp.br_bronze_etfiq_computed_capture_v1(u,repeat('a',64),rows),t);
    PERFORM pg_temp.br_bronze_record_retrieval_event_v1(e,101,(c->>'capture_id')::uuid,repeat('a',64),t);
    -- A false receipt cannot masquerade as a successful observation or failure.
    BEGIN
        INSERT INTO decision_radar_ingestion_receipts(run_key,indicator_code,source_provider,source_url,
            observation_ids,scoped_fact_ids,status,notes)
        VALUES('AUTO-ETFIQ-PAGE-'||e,'DR_EQ_VOO_TR1W','ETFIQ computed metrics',u,'{}','{}','FAILED',
            '{"matched_existing_ids":[]}'::jsonb);
        RAISE EXCEPTION 'UNEXPECTED_FORGED_FAILURE';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_PAGE_RECEIPT_FACT_SCOPE' THEN RAISE; END IF;
    END;
    outcome:=pg_temp.br_silver_etfiq_write_event_v1(e,targets);
    IF outcome->>'saved'<>'3' OR outcome->>'inserted'<>'3' THEN RAISE EXCEPTION 'ETFIQ_REAL_WRITE'; END IF;
    IF (SELECT count(*) FROM pg_temp.decision_radar_occurrence_queue_v1(clock_timestamp()) WHERE status='RESOLVED')<>3
        OR (SELECT count(*) FROM market_observations WHERE pg_temp.decision_radar_global_input_valid_v1(observation_id,
            clock_timestamp()))<>3
    THEN RAISE EXCEPTION 'ETFIQ_REAL_QUEUE_RESOLUTION'; END IF;
    previous:= (SELECT jsonb_agg(to_jsonb(r) ORDER BY indicator_code) FROM decision_radar_ingestion_receipts r);
    outcome:=pg_temp.br_silver_etfiq_write_event_v1(e,targets);
    IF outcome->>'status'<>'ALREADY_RECORDED' OR outcome->>'inserted'<>'0'
        OR previous IS DISTINCT FROM (SELECT jsonb_agg(to_jsonb(r) ORDER BY indicator_code) FROM
            decision_radar_ingestion_receipts r)
        OR has_function_privilege('service_role','pg_temp.br_etfiq_bind_page_receipt_v1()','EXECUTE')
    THEN RAISE EXCEPTION 'ETFIQ_REAL_REPLAY'; END IF;
    UPDATE pg_temp.br_control_execution_v1 SET state='SUCCEEDED',finished_at=clock_timestamp(),
        result_ref=(c->>'capture_id')::uuid WHERE execution_id=e;
    RAISE NOTICE
        'PASS: three verified observations and real queue resolutions; forged receipt '
        'rejected; replay unchanged';
END;
$test$;
