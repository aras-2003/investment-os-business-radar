-- Four-page synthetic route: ambiguous vintage markers and exact family diagnostics.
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
    d date:=(clock_timestamp() AT TIME ZONE 'America/New_York')::date-5;
    case_kind text:=__P02_CASE__;
    diagnostic_enabled boolean:=__P02_DIAGNOSTIC__;
    stale boolean:=case_kind IN ('stale_flow','repeat_stale');
    invalid_price boolean:=case_kind IN ('invalid_price','price_conflict');
    stale_price boolean:=case_kind='stale_price';
    flow_rejected boolean:=stale OR stale_price OR case_kind IN ('future_flow','missing_flow',
        'conflict_stale_first','conflict_fresh_first','bad_flow_date');
    price_rejected boolean:=stale_price OR invalid_price;
    fd date:=d-CASE WHEN stale OR stale_price OR case_kind='conflict_stale_first' THEN 6
        WHEN case_kind IN ('edge_flow','edge_price') THEN 5 ELSE 1 END;
    pd date:=d-CASE WHEN stale_price THEN 6 WHEN case_kind='edge_price' THEN 5 ELSE 0 END;
    fail_count int:=CASE WHEN stale_price THEN 55 WHEN flow_rejected THEN 22
        WHEN price_rejected THEN 33 ELSE 0 END;
    saved_count int:=61-fail_count;
    family_error jsonb:=CASE WHEN stale THEN '{"FLOW":"STALE_VINTAGE"}'::jsonb
        WHEN stale_price THEN '{"PRICE":"STALE_VINTAGE","FLOW":"STALE_VINTAGE"}'::jsonb
        WHEN flow_rejected THEN '{"FLOW":"INVALID_SCHEMA"}'::jsonb
        WHEN invalid_price THEN '{"PRICE":"INVALID_SCHEMA"}'::jsonb ELSE '{}'::jsonb END;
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
    bad_marker jsonb;
    receipt_snapshot jsonb;
BEGIN
    IF case_kind NOT IN ('fresh','stale_flow','stale_price','invalid_price','edge_flow','edge_price',
        'future_flow','missing_flow','repeat_stale','repeat_fresh','conflict_stale_first',
        'conflict_fresh_first','bad_flow_date','price_conflict') THEN
        RAISE EXCEPTION 'UNKNOWN_FAMILY_CASE';
    END IF;
    pages:=jsonb_build_array(
        jsonb_build_object('kind','SECTOR','url','https://etfiq.com/markets/sectors/','request_id',101,
            'html','<div data-markets-asof="'||pd||'"'||CASE WHEN case_kind='missing_flow' THEN ''
                WHEN case_kind='future_flow' THEN ' data-flows-asof-date="'||(d+6)||'"'
                WHEN case_kind='bad_flow_date' THEN ' data-flows-asof-date="2026-02-30"'
                ELSE ' data-flows-asof-date="'||fd||'"' END||'>'),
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
            CASE WHEN period LIKE 'FLOW%' THEN fd ELSE pd END AS v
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
        IF page.j->>'kind'='SECTOR' THEN
            IF case_kind='invalid_price' THEN html:=html||'P02_INVALID_PRICE'; END IF;
            IF case_kind='price_conflict' THEN
                html:=html||'<div data-markets-asof="'||(pd-1)||'">';
            ELSIF case_kind IN ('repeat_stale','repeat_fresh','conflict_stale_first','conflict_fresh_first') THEN
                html:=html||'<div data-flows-asof-date="'||CASE case_kind
                    WHEN 'conflict_stale_first' THEN d-1 WHEN 'conflict_fresh_first' THEN d-6 ELSE fd END||'">';
            END IF;
        END IF;
        INSERT INTO _http_response VALUES(req,200,false,NULL,t,html);

    END LOOP;
    FOR page IN SELECT j FROM jsonb_array_elements(pages) t(j) LOOP
        response:=pg_temp.br_bronze_etfiq_prepare_response_v1(k,(page.j->>'request_id')::bigint);
        IF response->>'status' IS DISTINCT FROM (CASE WHEN stale_price AND page.j->>'kind'='SECTOR'
                THEN 'ADAPTER_REJECTED' ELSE 'PREPARED' END)
            OR response->'errors' IS DISTINCT FROM (CASE WHEN page.j->>'kind'='SECTOR'
                THEN family_error ELSE '{}'::jsonb END)
            OR (NOT (stale_price AND page.j->>'kind'='SECTOR')
                AND jsonb_array_length(response#>'{envelope,rows}')<>jsonb_array_length(response->'targets')
                -(CASE WHEN page.j->>'kind'='SECTOR' THEN fail_count ELSE 0 END))
        THEN RAISE EXCEPTION 'FULL_ROUTE_PREPARE % % %',page.j->>'kind',response->>'status',response->'errors'; END IF;
        IF response->>'status'='PREPARED' THEN
            FOR bad_marker IN SELECT j FROM jsonb_array_elements(
                '[{},null,[],{"FLOW":"BOGUS"},{"PRICE":"STALE_VINTAGE","FLOW":"STALE_VINTAGE"}]'::jsonb
            ) t(j) LOOP
                BEGIN
                    PERFORM pg_temp.br_bronze_etfiq_store_computed_v1(
                        response->'envelope'||jsonb_build_object('family_errors',bad_marker),t);
                    RAISE EXCEPTION 'DIAGNOSTIC_ACCEPTED_INVALID';
                EXCEPTION WHEN raise_exception THEN
                    IF SQLERRM<>'ETFIQ_FAMILY_DIAGNOSTIC' THEN RAISE; END IF;
                END;
            END LOOP;
        END IF;
    END LOOP;
    started:=clock_timestamp();
    outcome:=pg_temp.br_control_process_etfiq_batch_v1(k);
    elapsed_ms:=round(extract(epoch from clock_timestamp()-started)*1000,3);
    IF outcome->>'status' IS DISTINCT FROM (CASE WHEN fail_count>0 THEN 'PARTIAL' ELSE 'VERIFIED' END)
        OR outcome->>'receipts' IS DISTINCT FROM '61'
        OR outcome->>'processed_pages' IS DISTINCT FROM '4'
        OR (SELECT count(*) FROM pg_temp.market_observations)<>saved_count
        OR (SELECT count(*) FROM pg_temp.decision_radar_ingestion_receipts WHERE status='SAVED_VERIFIED')<>saved_count
        OR (SELECT count(*) FROM pg_temp.decision_radar_ingestion_receipts WHERE status='FAILED')<>fail_count
        OR (SELECT count(*) FROM pg_temp.br_bronze_capture_v1)<>(CASE WHEN stale_price THEN 3 ELSE 4 END)
        OR (SELECT count(*) FROM pg_temp.br_bronze_retrieval_event_v1)<>(CASE WHEN stale_price THEN 3 ELSE 4 END)
        OR (SELECT count(*) FROM pg_temp.br_control_execution_v1 WHERE state='SUCCEEDED')
            <>(CASE WHEN stale_price THEN 3 ELSE 4 END)
        OR (SELECT count(*) FROM pg_temp.decision_radar_occurrence_queue_v1(clock_timestamp())
            WHERE status='RESOLVED')<>saved_count
        OR EXISTS(SELECT 1 FROM pg_temp.market_observations m WHERE NOT EXISTS(
            SELECT 1 FROM pg_temp.decision_radar_source_occurrences o
            WHERE o.indicator_code=m.indicator_code AND o.source_date=m.observation_date)
            OR m.observed_value<>CASE WHEN m.indicator_code LIKE '%FLOW%' THEN 1.2 ELSE 2.5 END)
        OR (SELECT count(*) FROM pg_temp.decision_radar_occurrence_attempts)<>fail_count
        OR (flow_rejected AND EXISTS(SELECT 1 FROM pg_temp.market_observations WHERE indicator_code LIKE '%FLOW%'))
        OR (price_rejected AND EXISTS(SELECT 1 FROM pg_temp.market_observations
            WHERE indicator_code LIKE 'DR_EQ_SECTOR_%' AND indicator_code NOT LIKE '%FLOW%'))
        OR (price_rejected AND NOT flow_rejected AND (SELECT count(*) FROM pg_temp.market_observations
            WHERE indicator_code LIKE '%FLOW%')<>22)
        OR EXISTS(SELECT 1 FROM pg_temp.decision_radar_global_runs)
        OR elapsed_ms>=600000
    THEN RAISE EXCEPTION 'FULL_ROUTE_PARITY %',outcome; END IF;
    IF EXISTS(SELECT 1 FROM pg_temp.decision_radar_ingestion_receipts WHERE status='FAILED'
        AND notes->>'reason' IS DISTINCT FROM (CASE WHEN stale AND diagnostic_enabled
            THEN 'STALE_VINTAGE' ELSE 'INVALID_SCHEMA' END))
    THEN RAISE EXCEPTION 'DIAGNOSTIC_RECEIPT_REASON'; END IF;
    IF (SELECT count(*) FROM pg_temp.br_bronze_capture_v1
        WHERE convert_from(body,'UTF8')::jsonb ? 'family_errors')
        <>(CASE WHEN diagnostic_enabled AND fail_count IN (22,33) THEN 1 ELSE 0 END)
        OR EXISTS(SELECT 1 FROM pg_temp.br_bronze_capture_v1
            WHERE convert_from(body,'UTF8')::jsonb ? 'family_errors'
            AND (source_url<>'https://etfiq.com/markets/sectors/'
                OR convert_from(body,'UTF8')::jsonb->'family_errors' IS DISTINCT FROM family_error))
    THEN RAISE EXCEPTION 'DIAGNOSTIC_CAPTURE_PROOF'; END IF;
    SELECT jsonb_agg(to_jsonb(r) ORDER BY indicator_code) INTO receipt_snapshot
        FROM pg_temp.decision_radar_ingestion_receipts r;
    DELETE FROM pg_temp._http_response;
    outcome:=pg_temp.br_control_process_etfiq_batch_v1(k);
    IF outcome->>'replay' IS DISTINCT FROM 'true' OR (SELECT count(*) FROM pg_temp.market_observations)<>saved_count
        OR (SELECT count(*) FROM pg_temp.decision_radar_ingestion_receipts)<>61
        OR (SELECT jsonb_agg(to_jsonb(r) ORDER BY indicator_code)
            FROM pg_temp.decision_radar_ingestion_receipts r) IS DISTINCT FROM receipt_snapshot
    THEN RAISE EXCEPTION 'FULL_ROUTE_REPLAY'; END IF;
    INSERT INTO etfiq_composition_result VALUES('full_route_ms',elapsed_ms::int,saved_count);
END;
$test$;
SELECT * FROM etfiq_composition_result;
