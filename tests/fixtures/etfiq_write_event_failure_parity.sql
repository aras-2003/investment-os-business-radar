-- Synthetic source rows and queue; no source rights or production transport asserted.
DO $test$
DECLARE
    t timestamptz:=clock_timestamp()-interval '1 minute';
    d date:=(t AT TIME ZONE 'America/New_York')::date-2;
    u text:='https://etfiq.com/markets/sectors/';
    eid uuid:=gen_random_uuid();
    rows jsonb;
    targets jsonb;
    cap jsonb;
    result jsonb;
    c text;
BEGIN
    SELECT jsonb_agg(jsonb_build_object(
        'code','DR_EQ_SECTOR_'||sector||'_'||period,'date',d,
        'window_start',d-CASE WHEN period='FLOW1M' THEN 30 ELSE 90 END,
        'value',CASE WHEN sector='ENERGY' AND period='FLOW1M' THEN NULL ELSE 1.2 END,
        'release_reference','ETFIQ '||d::text,'source_url',u,
        'capture_method','automated_etfiq_flow_display_v1','flow_as_of',d,'price_page_date',d+1,
        'window_basis','PUBLISHER_PAGE_WINDOW_NOT_FUND_DENOMINATOR',
        'methodology_url','https://etfiq.com/methodology/flows','flow_source_variant','hub',
        'funds_with_flow',4,'sector_fund_count',6)
        || CASE WHEN sector='ENERGY' AND period='FLOW1M'
            THEN '{"reason":"PERCENT_NOT_PUBLISHED"}'::jsonb ELSE '{}'::jsonb END)
    INTO rows
    FROM unnest(ARRAY['COMMUNICATIONS','CONSUMER_CYCLICAL','CONSUMER_DEFENSIVE','ENERGY','FINANCIALS',
        'HEALTH_CARE','INDUSTRIALS','MATERIALS','REAL_ESTATE','TECHNOLOGY','UTILITIES']) sector
    CROSS JOIN unnest(ARRAY['FLOW1M','FLOW3M']) period;
    FOR c IN SELECT unnest(ARRAY['DR_EQ_SECTOR_ENERGY_FLOW1M','DR_EQ_SECTOR_TECHNOLOGY_FLOW1M']) LOOP
        INSERT INTO market_indicators VALUES(c,true,'PERCENT');
        INSERT INTO market_source_candidates VALUES(c,'ETFIQ computed metrics',u,'APPROVED',0);
    END LOOP;
    INSERT INTO decision_radar_source_occurrences VALUES
        (11,'ETFIQ_COMPUTED','DR_EQ_SECTOR_ENERGY_FLOW1M','ETFIQ computed metrics',d,ARRAY[d],
            'ETFIQ '||d::text,'GLOBAL',t-interval '1 hour',t-interval '1 hour',t-interval '1 hour'),
        (12,'ETFIQ_COMPUTED','DR_EQ_SECTOR_TECHNOLOGY_FLOW1M','ETFIQ computed metrics',d+1,ARRAY[d+1],
            'ETFIQ '||(d+1)::text,'GLOBAL',t-interval '1 hour',t-interval '1 hour',t-interval '1 hour');
    INSERT INTO etfiq_test_queue VALUES(11,'DUE',t-interval '1 minute'),(12,'DUE',t-interval '1 minute');
    SELECT jsonb_agg(jsonb_build_object('occurrence_id',o.occurrence_id,'indicator_code',o.indicator_code,
        'source_date',o.source_date,'source_group',o.source_group,'source_provider',o.source_provider,
        'status',q.status,'next_check_at',q.next_check_at,'expected_dates',o.expected_dates))
    INTO targets FROM decision_radar_source_occurrences o JOIN etfiq_test_queue q USING(occurrence_id);
    cap:=pg_temp.br_bronze_etfiq_store_computed_v1(
        pg_temp.br_bronze_etfiq_computed_capture_v1(u,repeat('a',64),rows),t);
    INSERT INTO pg_temp.br_control_execution_v1(
        execution_id,request_id,transport_kind,state,requested_at,expires_at)
    VALUES(eid,1101,'DIRECT_ETFIQ_PAGE','REQUESTED',t-interval '1 minute',t+interval '10 minutes');
    PERFORM pg_temp.br_bronze_record_retrieval_event_v1(eid,1101,(cap->>'capture_id')::uuid,repeat('a',64),t);
    UPDATE market_source_candidates SET automation_status='REVOKED'
    WHERE indicator_code='DR_EQ_SECTOR_ENERGY_FLOW1M';
    BEGIN
        PERFORM pg_temp.br_silver_etfiq_write_event_v1(eid,targets);
        RAISE EXCEPTION 'TEST_REVOKED_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_WRITE_AUTHORITY' THEN RAISE; END IF;
    END;
    UPDATE market_source_candidates SET automation_status='APPROVED';
    result:=pg_temp.br_silver_etfiq_write_event_v1(eid,targets);
    IF result->>'inserted'<>'0' OR result->>'failed'<>'2'
        OR (SELECT count(*) FROM market_observations)<>0
        OR (SELECT count(*) FROM decision_radar_ingestion_receipts
            WHERE status='FAILED' AND cardinality(observation_ids)=0
                AND notes->>'reason' IN ('PERCENT_NOT_PUBLISHED','STALE_VINTAGE'))<>2
        OR (SELECT count(DISTINCT notes->>'reason') FROM decision_radar_ingestion_receipts)<>2
    THEN RAISE EXCEPTION 'TEST_FAILURE_CLASSIFICATION %',result; END IF;
    result:=pg_temp.br_silver_etfiq_write_event_v1(eid,targets);
    IF result->>'status'<>'ALREADY_RECORDED' OR result->>'inserted'<>'0'
        OR (SELECT count(*) FROM decision_radar_ingestion_receipts)<>2
        OR has_function_privilege('anon','pg_temp.br_silver_etfiq_write_event_v1(uuid,jsonb)','EXECUTE')
        OR has_function_privilege('authenticated','pg_temp.br_silver_etfiq_write_event_v1(uuid,jsonb)','EXECUTE')
        OR has_function_privilege('service_role','pg_temp.br_silver_etfiq_write_event_v1(uuid,jsonb)','EXECUTE')
    THEN RAISE EXCEPTION 'TEST_FAILURE_REPLAY_ACL'; END IF;
END;
$test$;
SELECT count(*) AS failure_receipts,count(DISTINCT notes->>'reason') AS failure_reasons
FROM decision_radar_ingestion_receipts;
