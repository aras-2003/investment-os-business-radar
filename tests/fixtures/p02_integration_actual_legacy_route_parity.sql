-- A historical in-flight legacy DUE fixture must continue to use provenance v1.
SAVEPOINT legacy_route;
ALTER TABLE pg_temp.etfiq_fetch_log DISABLE TRIGGER br_control_reserve_etfiq_dispatch_v1;
DO $probe$
DECLARE t timestamptz:=clock_timestamp()-interval '2 minutes';
    d date:=(t AT TIME ZONE 'America/New_York')::date-1;
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    c text:='DR_EQ_SPY_MA200_DISTANCE'; u text:='https://etfiq.com/funds/spy/technical/';
    prov text:='ETFIQ computed metrics'; actual jsonb; n int;
BEGIN
    INSERT INTO pg_temp.market_indicators VALUES(c,true,'PERCENT');
    INSERT INTO pg_temp.market_source_candidates(indicator_code,provider,source_url,automation_status,access_cost_pln)
        VALUES(c,prov,u,'APPROVED',0);
    INSERT INTO pg_temp.decision_radar_source_occurrences VALUES(1,c,prov,'ETFIQ_COMPUTED',
        d,ARRAY[d],'ETFIQ '||d::text,'GLOBAL',t-interval '1 day',t-interval '1 day',t-interval '1 day');
    INSERT INTO pg_temp.etfiq_fetch_log(run_key,mode,status,slot_at,dispatched_at,requests,due_ids)
        VALUES(k,'DUE','REQUESTED',t,t,jsonb_build_array(jsonb_build_object('kind','SPY','url',u,'request_id',101)),ARRAY[1::bigint]);
    INSERT INTO pg_temp._http_response VALUES(101,503,false,NULL,t,'synthetic unavailable');
    INSERT INTO pg_temp.decision_radar_ingestion_receipts(run_key,indicator_code,source_provider,source_url,status,
        scoped_fact_ids,observation_ids,notes) VALUES(k,c,prov,u,'FAILED','{}','{}',
        jsonb_build_object('target_occurrence_ids',jsonb_build_array(1))) RETURNING notes INTO actual;
    IF actual#>>'{worker_evidence,contract}' IS DISTINCT FROM 'worker_receipt_provenance_v1'
        OR actual#>>'{worker_evidence,worker}' IS DISTINCT FROM 'ETFIQ'
        OR actual#>>'{worker_evidence,run_key}' IS DISTINCT FROM k
        OR actual#>>'{worker_evidence,requests,0,http_status}' IS DISTINCT FROM '503'
        OR actual->>'provenance_kind' IS DISTINCT FROM 'AUTOMATED_WORKER_BOUND'
    THEN RAISE EXCEPTION 'LEGACY_ROUTE_REGRESSION'; END IF;
    INSERT INTO pg_temp.decision_radar_ingestion_receipts(run_key,indicator_code,source_provider,source_url,status,
        scoped_fact_ids,observation_ids,notes) VALUES('MANUAL-SYNTHETIC',c,prov,u,'FAILED','{}','{}',
        '{"synthetic":true}') RETURNING notes INTO actual;
    IF actual IS DISTINCT FROM '{"synthetic":true}'::jsonb THEN RAISE EXCEPTION 'MANUAL_ROUTE_REGRESSION'; END IF;
    BEGIN
        INSERT INTO pg_temp.decision_radar_ingestion_receipts(run_key,indicator_code,source_provider,source_url,status,
            scoped_fact_ids,observation_ids,notes) VALUES('AUTO-ETFIQ-PAGE-malformed',c,prov,u,'FAILED','{}','{}','{}');
        RAISE EXCEPTION 'TEST_FORGED_PAGE_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM='TEST_FORGED_PAGE_ACCEPTED' OR SQLERRM NOT LIKE 'ETFIQ_%' THEN RAISE; END IF;
    END;
    SELECT count(*) INTO n FROM pg_temp.decision_radar_ingestion_receipts;
    IF n<>2 OR EXISTS(SELECT 1 FROM pg_temp.br_control_execution_v1)
        OR EXISTS(SELECT 1 FROM pg_temp.br_bronze_retrieval_event_v1)
    THEN RAISE EXCEPTION 'LEGACY_ROUTE_COUNTS'; END IF;
END $probe$;
ROLLBACK TO SAVEPOINT legacy_route;
