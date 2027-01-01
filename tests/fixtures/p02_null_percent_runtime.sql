-- Four-page null-percent regression on synthetic clones; substitute fixed token.
-- Real admitted route functions; synthetic parser outputs, HTTP and queue.
CREATE TRIGGER p02_route_success_bind BEFORE INSERT ON pg_temp.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NOT (NEW.notes ? 'transport_failure_target'))
EXECUTE FUNCTION pg_temp.br_etfiq_bind_page_receipt_v1();
CREATE TRIGGER p02_route_failure_bind BEFORE INSERT ON pg_temp.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.notes ? 'transport_failure_target')
EXECUTE FUNCTION pg_temp.br_etfiq_bind_transport_failure_v1();
CREATE TEMP TABLE etfiq_composition_result(
    page text PRIMARY KEY,rows int,targets int
) ON COMMIT DROP;
DO $test$
DECLARE
    t timestamptz:=clock_timestamp()-interval '1 minute';
    d date:=(t AT TIME ZONE 'America/New_York')::date-5;
    fixed boolean:=__P02_FIXED__;
    fd date:=d-1;
    fail_count int:=1;
    saved_count int:=60;
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    pages jsonb;
    html text;
    url text;
    req bigint;
    page record;
    response jsonb;
    i bigint:=0;
    ids bigint[];
    outcome jsonb;
    started timestamptz;
    elapsed_ms numeric;
BEGIN
    pages:=jsonb_build_array(
        jsonb_build_object('kind','SECTOR','url','https://etfiq.com/markets/sectors/','request_id',101,
            'html','<div data-markets-asof="'||d||'" data-flows-asof-date="'||fd||'">'),
        jsonb_build_object('kind','VOO','url','https://etfiq.com/markets/','request_id',102,
            'html','<div data-markets-asof="'||d||'">'),
        jsonb_build_object('kind','RSP','url','https://etfiq.com/funds/rsp/technical/','request_id',103,
            'html','<script>{"dateModified":"'||d||'"}</script>'),
        jsonb_build_object('kind','SPY','url','https://etfiq.com/funds/spy/technical/','request_id',104,
            'html','<script>{"dateModified":"'||d||'"}</script>'));
    -- Independently define every approved test code and exact source vintage.
    FOR page IN SELECT * FROM (
        SELECT 'DR_EQ_SECTOR_'||sector||'_'||period AS code,
            'https://etfiq.com/markets/sectors/' AS u,
            CASE WHEN period LIKE 'FLOW%' THEN fd ELSE d END AS v
        FROM unnest(ARRAY['COMMUNICATIONS','CONSUMER_CYCLICAL','CONSUMER_DEFENSIVE',
            'ENERGY','FINANCIALS','HEALTH_CARE','INDUSTRIALS','MATERIALS','REAL_ESTATE',
            'TECHNOLOGY','UTILITIES']) sector
        CROSS JOIN unnest(ARRAY['TR1W','TR1M','TR3M','FLOW1M','FLOW3M']) period
        UNION ALL SELECT 'DR_EQ_VOO_'||w1,'https://etfiq.com/markets/',d
        FROM unnest(ARRAY['TR1W','TR1M','TR3M']) w1
        UNION ALL SELECT 'DR_EQ_'||fund||'_TR3M','https://etfiq.com/funds/rsp/technical/',d
        FROM unnest(ARRAY['RSP','IVV']) fund
        UNION ALL SELECT 'DR_EQ_SPY_MA200_DISTANCE','https://etfiq.com/funds/spy/technical/',d
    ) q ORDER BY code LOOP
        i:=i+1;
        INSERT INTO market_indicators VALUES(page.code,true);
        INSERT INTO market_source_candidates(
            indicator_code,provider,source_url,automation_status,access_cost_pln)
        VALUES(page.code,'ETFIQ computed metrics',page.u,'APPROVED',0);
        INSERT INTO decision_radar_source_occurrences VALUES(
            i,page.code,page.v,'ETFIQ_COMPUTED','ETFIQ computed metrics',ARRAY[page.v],
            'ETFIQ '||page.v::text,'GLOBAL',t-interval '1 hour',t-interval '1 hour',t-interval '1 hour');
        INSERT INTO etfiq_queue VALUES(i,'DUE',t-interval '1 day');
    END LOOP;
    SELECT array_agg(occurrence_id ORDER BY occurrence_id) INTO ids FROM decision_radar_source_occurrences;
    INSERT INTO etfiq_fetch_log VALUES(k,'DUE','REQUESTED',t,t,
        (SELECT jsonb_agg(j-'html') FROM jsonb_array_elements(pages) t(j)),ids,NULL);
    FOR page IN SELECT j FROM jsonb_array_elements(pages) t(j) LOOP
        req:=(page.j->>'request_id')::bigint;
        url:=page.j->>'url';
        html:='<link rel="canonical" href="'||url||'">'||(page.j->>'html')||'P02_SYNTHETIC_FAMILY'||repeat(' ',10000);
        INSERT INTO _http_response VALUES(req,200,false,NULL,t,html);

    END LOOP;
    FOR page IN SELECT j FROM jsonb_array_elements(pages) t(j) LOOP
        response:=pg_temp.br_bronze_etfiq_prepare_response_v1(k,(page.j->>'request_id')::bigint);
        IF response->>'status' IS DISTINCT FROM 'PREPARED'
            OR response->'errors' IS DISTINCT FROM '{}'::jsonb
            OR jsonb_array_length(response#>'{envelope,rows}')<>jsonb_array_length(response->'targets')
        THEN RAISE EXCEPTION 'FULL_ROUTE_PREPARE % % %',page.j->>'kind',response->>'status',response->'errors'; END IF;
    END LOOP;
    started:=clock_timestamp();
    IF NOT fixed THEN
        BEGIN
            PERFORM pg_temp.br_control_process_etfiq_batch_v1(k);
            RAISE EXCEPTION 'NULL_PERCENT_UNEXPECTED_SUCCESS';
        EXCEPTION WHEN raise_exception THEN
            IF SQLERRM IS DISTINCT FROM 'ETFIQ_ATTEMPT_RECEIPT' THEN RAISE; END IF;
        END;
        IF EXISTS(SELECT 1 FROM pg_temp.market_observations)
            OR EXISTS(SELECT 1 FROM pg_temp.decision_radar_ingestion_receipts)
            OR EXISTS(SELECT 1 FROM pg_temp.decision_radar_occurrence_attempts)
            OR EXISTS(SELECT 1 FROM pg_temp.br_bronze_capture_v1)
            OR EXISTS(SELECT 1 FROM pg_temp.br_bronze_retrieval_event_v1)
            OR EXISTS(SELECT 1 FROM pg_temp.br_control_execution_v1 WHERE state<>'REQUESTED')
            OR EXISTS(SELECT 1 FROM pg_temp.etfiq_fetch_log WHERE receipt_finalized_at IS NOT NULL)
        THEN RAISE EXCEPTION 'NULL_PERCENT_BASELINE_ROLLBACK'; END IF;
        RETURN;
    END IF;
    outcome:=pg_temp.br_control_process_etfiq_batch_v1(k);
    elapsed_ms:=round(extract(epoch from clock_timestamp()-started)*1000,3);
    IF outcome->>'status' IS DISTINCT FROM (CASE WHEN fail_count>0 THEN 'PARTIAL' ELSE 'VERIFIED' END)
        OR outcome->>'receipts' IS DISTINCT FROM '61'
        OR outcome->>'processed_pages' IS DISTINCT FROM '4'
        OR (SELECT count(*) FROM pg_temp.market_observations)<>saved_count
        OR (SELECT count(*) FROM pg_temp.decision_radar_ingestion_receipts WHERE status='SAVED_VERIFIED')<>saved_count
        OR (SELECT count(*) FROM pg_temp.decision_radar_ingestion_receipts WHERE status='FAILED')<>fail_count
        OR (SELECT count(*) FROM pg_temp.br_bronze_capture_v1)<>4
        OR (SELECT count(*) FROM pg_temp.br_bronze_retrieval_event_v1)<>4
        OR (SELECT count(*) FROM pg_temp.br_control_execution_v1 WHERE state='SUCCEEDED')<>4
        OR (SELECT count(*) FROM pg_temp.decision_radar_occurrence_queue_v1(clock_timestamp())
            WHERE status='RESOLVED')<>saved_count
        OR EXISTS(SELECT 1 FROM pg_temp.market_observations m WHERE NOT EXISTS(
            SELECT 1 FROM pg_temp.decision_radar_source_occurrences o
            WHERE o.indicator_code=m.indicator_code AND o.source_date=m.observation_date)
            OR m.observed_value<>CASE WHEN m.indicator_code LIKE '%FLOW%' THEN 1.2 ELSE 2.5 END)
        OR (SELECT count(*) FROM pg_temp.decision_radar_occurrence_attempts)<>fail_count
        OR EXISTS(SELECT 1 FROM pg_temp.market_observations WHERE indicator_code='DR_EQ_SECTOR_ENERGY_FLOW1M')
        OR NOT EXISTS(SELECT 1 FROM pg_temp.decision_radar_ingestion_receipts r
            JOIN pg_temp.decision_radar_occurrence_attempts a USING(receipt_id)
            WHERE r.indicator_code='DR_EQ_SECTOR_ENERGY_FLOW1M' AND r.status='FAILED'
                AND r.notes->>'reason'='PERCENT_NOT_PUBLISHED' AND cardinality(r.observation_ids)=0
                AND a.binding_kind='BOUND_SOURCE_FAILURE')
        OR EXISTS(SELECT 1 FROM pg_temp.decision_radar_global_runs)
        OR elapsed_ms>=600000
    THEN RAISE EXCEPTION 'FULL_ROUTE_PARITY %',outcome; END IF;
    DELETE FROM pg_temp._http_response;
    outcome:=pg_temp.br_control_process_etfiq_batch_v1(k);
    IF outcome->>'replay' IS DISTINCT FROM 'true' OR (SELECT count(*) FROM pg_temp.market_observations)<>saved_count
        OR (SELECT count(*) FROM pg_temp.decision_radar_ingestion_receipts)<>61
        OR (SELECT count(*) FROM pg_temp.decision_radar_occurrence_attempts)<>1
    THEN RAISE EXCEPTION 'FULL_ROUTE_REPLAY'; END IF;
    INSERT INTO etfiq_composition_result VALUES('full_route_ms',elapsed_ms::int,saved_count);
END;
$test$;
SELECT * FROM etfiq_composition_result;
