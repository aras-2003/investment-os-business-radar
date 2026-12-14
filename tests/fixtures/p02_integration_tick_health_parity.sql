-- Synthetic mixed batch: pending, 60 valid metrics, one invalid HTTP page.
CREATE TEMP TABLE etfiq_reserved_result(page text PRIMARY KEY,rows int) ON COMMIT DROP;
DO $test$
DECLARE
    t timestamptz:=clock_timestamp()-interval '1 minute';
    d date:=(t AT TIME ZONE 'America/New_York')::date-1;
    fd date:=d-1;
    k text:='AUTO-ETFIQ-'||to_char(t AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI');
    pages jsonb;
    html text;
    sector_html text;
    flow_html text;
    windows text:='';
    voo_html text:='';
    slug text;
    nm text;
    w text;
    start_day date;
    url text;
    req bigint;
    page record;
    response jsonb;
    cap jsonb;
    outcome jsonb;
    replay jsonb;
    eid uuid;
    c text;
    i bigint:=0;
    vintage date;
    expected_value numeric;
    cutoff timestamptz;
    ids bigint[];
BEGIN
    FOREACH w IN ARRAY ARRAY['1W','1M','3M'] LOOP
        start_day:=d-CASE w WHEN '1W' THEN 7 WHEN '1M' THEN 30 ELSE 90 END;
        windows:=windows||'<div data-window="'||w||'" data-from="'||start_day
            ||'" data-to="'||d||'"></div>';
        voo_html:=voo_html||'<div data-window="'||w||'" data-from="'||start_day
            ||'" data-to="'||d||'" data-largest="VOO" data-largest-v="2.5">'
            ||'<span>VOO +2.5% · median of</span></div>';
    END LOOP;
    sector_html:='<table data-markets-heat-table="returns">median total return';
    flow_html:='<section id="flows" data-flows-asof-date="'||fd
        ||'">Net flows by segment /methodology/flows';
    FOREACH nm IN ARRAY ARRAY['communications','consumer-cyclical','consumer-defensive',
        'energy','financials','health-care','industrials','materials','real-estate',
        'technology','utilities'] LOOP
        slug:=CASE nm WHEN 'financials' THEN 'sector-financial'
            WHEN 'health-care' THEN 'sector-health' WHEN 'real-estate' THEN 'real-estate'
            ELSE 'sector-'||nm END;
        sector_html:=sector_html||'<tr data-grid-kind="sectors" data-grid-group="'||slug||'">';
        flow_html:=flow_html||'<tr id="flows-'||slug||'">';
        FOREACH w IN ARRAY ARRAY['1W','1M','3M'] LOOP
            sector_html:=sector_html||'<td data-window="'||w||'" data-median="2.5" data-n="4">'
                ||'<span class="v">+2.5%</span></td>';
            IF w<>'1W' THEN
                flow_html:=flow_html||'<td data-window="'||w
                    ||'" data-flow-pct="1.2" data-with-flow="4" data-funds="6" data-source="hub">'
                    ||'<span class="note">+1.2%</span></td>';
            END IF;
        END LOOP;
        sector_html:=sector_html||'</tr>';
        flow_html:=flow_html||'</tr>';
    END LOOP;
    sector_html:=sector_html||'</table>';
    flow_html:=flow_html||'</section>';
    pages:=jsonb_build_array(
        jsonb_build_object('kind','SECTOR','url','https://etfiq.com/markets/sectors/','request_id',101,
            'html','<div data-markets-asof="'||d||'">'||windows||sector_html||flow_html),
        jsonb_build_object('kind','VOO','url','https://etfiq.com/markets/','request_id',102,
            'html','<div data-markets-asof="'||d||'">'||voo_html),
        jsonb_build_object('kind','RSP','url','https://etfiq.com/funds/rsp/technical/','request_id',103,
            'html','<script>{"dateModified":"'||d||'"}</script><div aria-label="RSP daily chart, 200 days to '
                ||to_char(d,'Mon DD, YYYY')||': close, adjusted for distributions,">'
                ||'<section id="rs"><span>RSP</span><span>IVV</span><td><span>3 months from '
                ||to_char(d-90,'Mon DD, YYYY')||'</span></td><td><span>+2.5%</span></td>'
                ||'<td><span>+2.5%</span></td></section>'),
        jsonb_build_object('kind','SPY','url','https://etfiq.com/funds/spy/technical/','request_id',104,
            'html','<script>{"dateModified":"'||d||'"}</script><div aria-label="SPY daily chart, 200 days to '
                ||to_char(d,'Mon DD, YYYY')||': close, adjusted for distributions, 102.5, '
                ||'50-day average 101, 200-day average 100"></div>'
                ||'<tr data-tz-ma="SMA 200" data-tz-v="100"><span>+2.5%</span></tr>')
    );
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
        INSERT INTO market_indicators VALUES(page.code,true,'PERCENT');
        INSERT INTO market_source_candidates(indicator_code,provider,source_url,automation_status,access_cost_pln)
        VALUES(page.code,'ETFIQ computed metrics',page.u,'APPROVED',0);
        INSERT INTO decision_radar_source_occurrences VALUES(
            i,page.code,'ETFIQ computed metrics','ETFIQ_COMPUTED',page.v,ARRAY[page.v],
            'ETFIQ '||page.v::text,'GLOBAL',t-interval '1 hour',t-interval '1 hour',
            pg_temp.decision_radar_warsaw_slot_v1(t,'FLOOR')-interval '1 hour');
    END LOOP;
    SELECT array_agg(occurrence_id ORDER BY occurrence_id) INTO ids FROM decision_radar_source_occurrences;
    INSERT INTO etfiq_fetch_log(run_key,mode,status,slot_at,dispatched_at,requests,due_ids,original_due_ids)
    VALUES(k,'DUE','REQUESTED',t,t,
        (SELECT jsonb_agg(j-'html') FROM jsonb_array_elements(pages) t(j)),ids,NULL);
    outcome:=pg_temp.etfiq_tick_v1(false);
    IF outcome->>'status'<>'PENDING_HTTP' OR outcome->>'processed_pages'<>'0'
        OR EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts)
    THEN RAISE EXCEPTION 'P07_ROUTE_EMPTY_PENDING'; END IF;
    FOR page IN SELECT j FROM jsonb_array_elements(pages) t(j) LOOP
        req:=(page.j->>'request_id')::bigint;
        url:=page.j->>'url';
        IF req=104 THEN CONTINUE; END IF;
        html:='<link rel="canonical" href="'||url||'">'||(page.j->>'html')||repeat(' ',10000);
        INSERT INTO _http_response VALUES(req,200,false,NULL,t,html);
    END LOOP;
    BEGIN
        PERFORM pg_temp.etfiq_tick_v1(false);
        RAISE EXCEPTION 'P07_ROUTE_ROLLBACK';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'P07_ROUTE_ROLLBACK' THEN RAISE; END IF;
    END;
    IF EXISTS(SELECT 1 FROM market_observations)
        OR EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts)
        OR EXISTS(SELECT 1 FROM pg_temp.br_bronze_retrieval_event_v1)
        OR EXISTS(SELECT 1 FROM pg_temp.br_control_execution_v1 WHERE state<>'REQUESTED')
    THEN RAISE EXCEPTION 'P07_ROUTE_ATOMIC'; END IF;
    outcome:=pg_temp.etfiq_tick_v1(false);
    IF outcome->>'status'<>'PENDING_HTTP' OR outcome->>'processed_pages'<>'3'
        OR (SELECT count(*) FROM market_observations)<>60
        OR (SELECT count(*) FROM pg_temp.br_control_execution_v1 WHERE state='REQUESTED')<>1
        OR EXISTS(SELECT 1 FROM etfiq_fetch_log WHERE receipt_finalized_at IS NOT NULL)
    THEN RAISE EXCEPTION 'P07_ROUTE_PARTIAL_PENDING %',outcome; END IF;
    DELETE FROM _http_response WHERE id IN (101,102,103);
    outcome:=pg_temp.etfiq_tick_v1(false);
    IF outcome->>'status'<>'PENDING_HTTP' OR outcome->>'processed_pages'<>'0'
        OR (SELECT count(*) FROM market_observations)<>60
    THEN RAISE EXCEPTION 'P07_ROUTE_PENDING_REPLAY'; END IF;
    INSERT INTO _http_response VALUES(104,503,false,NULL,t,'synthetic unavailable');
    outcome:=pg_temp.etfiq_tick_v1(false);
    IF outcome->>'status'<>'PARTIAL' OR outcome->>'settlement_status'<>'FINALIZED'
        OR outcome->>'processed_pages'<>'1' OR outcome->>'failures'<>'1'
        OR outcome->>'original_count'<>'61' OR outcome->>'receipts'<>'61'
        OR (SELECT count(*) FROM decision_radar_ingestion_receipts)<>61
        OR (SELECT count(*) FROM pg_temp.br_bronze_retrieval_event_v1)<>3
        OR (SELECT count(*) FROM decision_radar_occurrence_attempts)<>1
        OR (SELECT count(*) FROM pg_temp.decision_radar_occurrence_queue_v1(clock_timestamp())
            WHERE status='RESOLVED')<>60
        OR EXISTS(SELECT 1 FROM decision_radar_global_runs)
    THEN RAISE EXCEPTION 'P07_ROUTE_SETTLEMENT %',outcome; END IF;
    -- Exact audit and complete health consume the same real bound receipts.
    DECLARE
        audit jsonb; health jsonb; etf jsonb;
    BEGIN
        audit:=pg_temp.worker_receipt_audit_v1();
        health:=pg_temp.runtime_health_v1();
        SELECT s INTO STRICT etf FROM jsonb_array_elements(health->'sources') s WHERE s->>'code'='ETFIQ_COMPUTED';
        IF audit->>'status'<>'OBSERVED_INTERNAL_EVIDENCE'
            OR audit->>'receipts'<>'61' OR audit->>'valid_bindings'<>'61'
            OR audit->>'failed_receipts'<>'1' OR audit->>'source_finalization_evidence_gaps'<>'0'
            OR jsonb_array_length(health->'sources')<>9 OR etf->>'fetch_status'<>'PARTIAL'
            OR etf->>'runtime_status'<>'ATTENTION' OR (etf->>'last_fetch_data_date')::date<>d
        THEN RAISE EXCEPTION 'ACTUAL_TICK_MONITOR_PARITY % %',audit,etf; END IF;
        -- A legacy FAILED batch without receipts remains a visible evidence gap.
        BEGIN
            UPDATE pg_temp.etfiq_fetch_log SET status='FAILED' WHERE run_key='AUTO-ETFIQ-20240101-0800';
            audit:=pg_temp.worker_receipt_audit_v1();
            IF audit->>'status'<>'EVIDENCE_GAP' OR audit->>'valid_bindings'<>'61'
                OR audit->>'source_finalization_evidence_gaps'<>'0'
            THEN RAISE EXCEPTION 'ACTUAL_MONITOR_LEGACY_GAP'; END IF;
            RAISE EXCEPTION 'LEGACY_GAP_ROLLBACK';
        EXCEPTION WHEN raise_exception THEN
            IF SQLERRM<>'LEGACY_GAP_ROLLBACK' THEN RAISE; END IF;
        END;
        BEGIN
            UPDATE pg_temp.etfiq_fetch_log SET page_results=jsonb_set(page_results,
                '{dispositions,0,occurrence_id}','999999') WHERE run_key=k;
            audit:=pg_temp.worker_receipt_audit_v1();
            health:=pg_temp.runtime_health_v1();
            SELECT s INTO STRICT etf FROM jsonb_array_elements(health->'sources') s WHERE s->>'code'='ETFIQ_COMPUTED';
            IF audit->>'status'<>'EVIDENCE_GAP' OR audit->>'receipts'<>'61' OR audit->>'valid_bindings'<>'0'
                OR audit->>'source_finalization_evidence_gaps'<>'1' OR etf->>'fetch_status'<>'EVIDENCE_GAP'
                OR etf->>'runtime_status'<>'DEGRADED' OR etf->>'last_fetch_data_date' IS NOT NULL
            THEN RAISE EXCEPTION 'ACTUAL_MONITOR_GAP % %',audit,etf; END IF;
            RAISE EXCEPTION 'CORRUPT_ROLLBACK';
        EXCEPTION WHEN raise_exception THEN
            IF SQLERRM<>'CORRUPT_ROLLBACK' THEN RAISE; END IF;
        END;
    END;
    -- Old terminal event-bound batch must not enter the legacy archive path.
    UPDATE etfiq_fetch_log SET finished_at=now()-interval '2 minutes',
        receipt_finalized_at=now()-interval '2 minutes' WHERE run_key=k;
    -- The legacy row was seeded before installing the reservation trigger.
    UPDATE etfiq_fetch_log SET archived_at=NULL,archive_attempts=0
    WHERE run_key='AUTO-ETFIQ-20240101-0800';
    outcome:=pg_temp.etfiq_tick_v1(false);
    IF outcome->>'status'<>'FINALIZED'
        OR outcome->>'run_key'<>'AUTO-ETFIQ-20240101-0800'
        OR NOT EXISTS(SELECT 1 FROM etfiq_fetch_log WHERE run_key='AUTO-ETFIQ-20240101-0800'
            AND archived_at IS NOT NULL AND archive_attempts=1)
        OR NOT EXISTS(SELECT 1 FROM etfiq_fetch_log WHERE run_key=k
            AND archived_at IS NULL AND archive_attempts=0 AND archive_error IS NULL)
        OR EXISTS(SELECT 1 FROM decision_radar_global_runs)
    THEN RAISE EXCEPTION 'P07_TICK_LEGACY_ISOLATION %',outcome; END IF;
END;
$test$;
