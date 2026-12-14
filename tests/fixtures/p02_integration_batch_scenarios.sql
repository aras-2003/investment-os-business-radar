SAVEPOINT scenario_full;
-- Synthetic full 61-code reserved transport-to-Silver composition; actual queue, Gold and parser definitions
-- loaded separately.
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
            'ETFIQ '||page.v::text,'GLOBAL',t-interval '1 hour',t-interval '1 hour',t-interval '1 hour');
    END LOOP;
    SELECT array_agg(occurrence_id ORDER BY occurrence_id) INTO ids FROM decision_radar_source_occurrences;
    INSERT INTO etfiq_fetch_log(run_key,mode,status,slot_at,dispatched_at,requests,due_ids,original_due_ids)
    VALUES(k,'DUE','REQUESTED',t,t,
        (SELECT jsonb_agg(j-'html') FROM jsonb_array_elements(pages) t(j)),ids,NULL);
    FOR page IN SELECT j FROM jsonb_array_elements(pages) t(j) LOOP
        req:=(page.j->>'request_id')::bigint;
        url:=page.j->>'url';
        SELECT execution_id INTO STRICT eid FROM pg_temp.br_control_execution_v1 WHERE request_id=req;
        html:='<link rel="canonical" href="'||url||'">'||(page.j->>'html')||repeat(' ',10000);
        INSERT INTO _http_response VALUES(req,200,false,NULL,t,html);
        IF req=104 THEN
            BEGIN
                outcome:=pg_temp.br_control_finalize_etfiq_page_v1(eid);
                RAISE EXCEPTION 'SILVER_ROLLBACK_PROBE';
            EXCEPTION WHEN raise_exception THEN
                IF SQLERRM<>'SILVER_ROLLBACK_PROBE' THEN RAISE; END IF;
            END;
            IF EXISTS(SELECT 1 FROM pg_temp.br_bronze_retrieval_event_v1 WHERE execution_id=eid)
                OR EXISTS(SELECT 1 FROM pg_temp.br_bronze_capture_v1 WHERE source_url=url)
                OR NOT EXISTS(SELECT 1 FROM pg_temp.br_control_execution_v1
                    WHERE execution_id=eid AND state='REQUESTED')
                OR EXISTS(SELECT 1 FROM market_observations WHERE source_url=url)
                OR EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts WHERE source_url=url)
            THEN RAISE EXCEPTION 'SILVER_ATOMIC_ROLLBACK'; END IF;
        END IF;
        outcome:=pg_temp.br_control_finalize_etfiq_page_v1(eid);
        IF outcome->>'status' IS DISTINCT FROM 'FINALIZED'
            OR (outcome->>'saved')::int<>(CASE WHEN req=101 THEN 55 WHEN req=102 THEN 3 WHEN req=103 THEN 2 ELSE 1 END)
            OR (outcome->>'failed')::int<>0
            OR NOT EXISTS(SELECT 1 FROM pg_temp.br_bronze_retrieval_event_v1 r
                WHERE r.execution_id=eid AND r.response_sha256=encode(sha256(convert_to(html,'UTF8')),'hex'))
        THEN RAISE EXCEPTION 'P07_FINALIZE_PARITY % %',req,outcome; END IF;
        DELETE FROM _http_response WHERE id=req;
        replay:=pg_temp.br_control_finalize_etfiq_page_v1(eid);
        IF replay->>'status'<>'ALREADY_TERMINAL' OR replay->>'state'<>'SUCCEEDED'
            OR replay->>'capture_id' IS DISTINCT FROM outcome->>'capture_id'
        THEN RAISE EXCEPTION 'P07_FINALIZE_REPLAY'; END IF;
        INSERT INTO etfiq_reserved_result VALUES(page.j->>'kind',(outcome->>'receipts')::int);
    END LOOP;
    IF (SELECT count(*) FROM market_observations)<>61
        OR (SELECT count(*) FROM decision_radar_ingestion_receipts)<>61
        OR (SELECT count(*) FROM pg_temp.decision_radar_occurrence_queue_v1(clock_timestamp()) WHERE
            status='RESOLVED')<>61
        OR (SELECT count(*) FROM pg_temp.br_control_execution_v1 WHERE state='SUCCEEDED')<>4
        OR (SELECT count(*) FROM pg_temp.br_bronze_capture_v1)<>4
        OR (SELECT count(*) FROM pg_temp.br_bronze_retrieval_event_v1)<>4
        OR EXISTS(SELECT 1 FROM market_observations
            WHERE observation_date<>CASE WHEN indicator_code LIKE '%FLOW%' THEN fd ELSE d END
                OR observed_value<>CASE WHEN indicator_code LIKE '%FLOW%' THEN 1.2 ELSE 2.5 END
                OR NOT pg_temp.decision_radar_global_input_valid_v1(observation_id,clock_timestamp()))
        OR EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts WHERE notes?'group_payload')
    THEN RAISE EXCEPTION 'SILVER_FULL_PARITY'; END IF;
END;
$test$;
-- After full or partial page composition; verify atomic marker and no duplicate attempts.
DO $test$
DECLARE
    k text;
    n int;
    outcome jsonb;
    expected_status text;
BEGIN
    SELECT run_key INTO STRICT k FROM etfiq_fetch_log;
    SELECT count(*) INTO n FROM decision_radar_ingestion_receipts WHERE status='FAILED';
    expected_status:=CASE WHEN n=0 THEN 'VERIFIED' ELSE 'PARTIAL' END;
    BEGIN
        PERFORM pg_temp.br_control_finalize_etfiq_batch_v1(k);
        RAISE EXCEPTION 'P07_BATCH_ROLLBACK';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'P07_BATCH_ROLLBACK' THEN RAISE; END IF;
    END;
    IF EXISTS(SELECT 1 FROM etfiq_fetch_log WHERE receipt_finalized_at IS NOT NULL)
        OR EXISTS(SELECT 1 FROM decision_radar_occurrence_attempts)
    THEN RAISE EXCEPTION 'P07_BATCH_ATOMIC'; END IF;
    outcome:=pg_temp.br_control_finalize_etfiq_batch_v1(k);
    IF outcome->>'status'<>'FINALIZED' OR outcome->>'batch_status'<>expected_status
        OR outcome->>'original_count'<>'61' OR outcome->>'receipts'<>'61'
        OR (outcome->>'failures')::int<>n
        OR (SELECT count(*) FROM decision_radar_occurrence_attempts)<>n
        OR NOT EXISTS(SELECT 1 FROM etfiq_fetch_log WHERE status=expected_status
            AND receipt_finalized_at=finished_at AND jsonb_array_length(page_results->'dispositions')=61)
        OR EXISTS(SELECT 1 FROM decision_radar_global_runs)
    THEN RAISE EXCEPTION 'P07_BATCH_PARITY %',outcome; END IF;
    IF pg_temp.br_control_finalize_etfiq_batch_v1(k)->>'status'<>'ALREADY_FINALIZED'
        OR (SELECT count(*) FROM decision_radar_occurrence_attempts)<>n
    THEN RAISE EXCEPTION 'P07_BATCH_REPLAY'; END IF;
END;
$test$;

ROLLBACK TO SAVEPOINT scenario_full;
SAVEPOINT scenario_partial;
-- Synthetic full 61-code reserved transport-to-Silver composition; actual queue, Gold and parser definitions
-- loaded separately.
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
        UNION ALL SELECT 'DR_EQ_SPY_MA200_DISTANCE','https://etfiq.com/funds/spy/technical/',d-1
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
    FOR page IN SELECT j FROM jsonb_array_elements(pages) t(j) LOOP
        req:=(page.j->>'request_id')::bigint;
        url:=page.j->>'url';
        SELECT execution_id INTO STRICT eid FROM pg_temp.br_control_execution_v1 WHERE request_id=req;
        html:='<link rel="canonical" href="'||url||'">'||(page.j->>'html')||repeat(' ',10000);
        IF req=101 THEN html:=replace(html,'data-with-flow="4"','data-with-flow="0"'); END IF;
        INSERT INTO _http_response VALUES(req,200,false,NULL,t,html);
        IF req=104 THEN
            BEGIN
                outcome:=pg_temp.br_control_finalize_etfiq_page_v1(eid);
                RAISE EXCEPTION 'SILVER_ROLLBACK_PROBE';
            EXCEPTION WHEN raise_exception THEN
                IF SQLERRM<>'SILVER_ROLLBACK_PROBE' THEN RAISE; END IF;
            END;
            IF EXISTS(SELECT 1 FROM pg_temp.br_bronze_retrieval_event_v1 WHERE execution_id=eid)
                OR EXISTS(SELECT 1 FROM pg_temp.br_bronze_capture_v1 WHERE source_url=url)
                OR NOT EXISTS(SELECT 1 FROM pg_temp.br_control_execution_v1
                    WHERE execution_id=eid AND state='REQUESTED')
                OR EXISTS(SELECT 1 FROM market_observations WHERE source_url=url)
                OR EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts WHERE source_url=url)
            THEN RAISE EXCEPTION 'SILVER_ATOMIC_ROLLBACK'; END IF;
        END IF;
        outcome:=pg_temp.br_control_finalize_etfiq_page_v1(eid);
        IF outcome->>'status' IS DISTINCT FROM 'FINALIZED'
            OR (outcome->>'saved')::int<>(CASE WHEN req=101 THEN 33 WHEN req=102 THEN 3 WHEN req=103 THEN 2 ELSE 0 END)
            OR (outcome->>'failed')::int<>(CASE WHEN req=101 THEN 22 WHEN req=104 THEN 1 ELSE 0 END)
            OR NOT EXISTS(SELECT 1 FROM pg_temp.br_bronze_retrieval_event_v1 r
                WHERE r.execution_id=eid AND r.response_sha256=encode(sha256(convert_to(html,'UTF8')),'hex'))
        THEN RAISE EXCEPTION 'P07_FINALIZE_PARITY % %',req,outcome; END IF;
        DELETE FROM _http_response WHERE id=req;
        replay:=pg_temp.br_control_finalize_etfiq_page_v1(eid);
        IF replay->>'status'<>'ALREADY_TERMINAL' OR replay->>'state'<>'SUCCEEDED'
            OR replay->>'capture_id' IS DISTINCT FROM outcome->>'capture_id'
        THEN RAISE EXCEPTION 'P07_FINALIZE_REPLAY'; END IF;
        INSERT INTO etfiq_reserved_result VALUES(page.j->>'kind',(outcome->>'receipts')::int);
    END LOOP;
    IF (SELECT count(*) FROM market_observations)<>38
        OR (SELECT count(*) FROM decision_radar_ingestion_receipts)<>61
        OR (SELECT count(*) FROM pg_temp.decision_radar_occurrence_queue_v1(clock_timestamp()) WHERE
            status='RESOLVED')<>38
        OR (SELECT count(*) FROM pg_temp.br_control_execution_v1 WHERE state='SUCCEEDED')<>4
        OR (SELECT count(*) FROM pg_temp.br_bronze_capture_v1)<>4
        OR (SELECT count(*) FROM pg_temp.br_bronze_retrieval_event_v1)<>4
        OR EXISTS(SELECT 1 FROM market_observations
            WHERE observation_date<>CASE WHEN indicator_code LIKE '%FLOW%' THEN fd ELSE d END
                OR observed_value<>CASE WHEN indicator_code LIKE '%FLOW%' THEN 1.2 ELSE 2.5 END
                OR NOT pg_temp.decision_radar_global_input_valid_v1(observation_id,clock_timestamp()))
        OR (SELECT count(*) FROM decision_radar_ingestion_receipts WHERE status='FAILED' AND
            notes->>'reason'='INVALID_SCHEMA')<>22
        OR (SELECT count(*) FROM decision_radar_ingestion_receipts WHERE status='FAILED' AND
            notes->>'reason'='STALE_VINTAGE')<>1
        OR EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts WHERE status='FAILED' AND
            cardinality(observation_ids)<>0)
        OR EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts WHERE notes?'group_payload')
    THEN RAISE EXCEPTION 'SILVER_FULL_PARITY'; END IF;
END;
$test$;
-- After full or partial page composition; verify atomic marker and no duplicate attempts.
DO $test$
DECLARE
    k text;
    n int;
    outcome jsonb;
    expected_status text;
BEGIN
    SELECT run_key INTO STRICT k FROM etfiq_fetch_log;
    SELECT count(*) INTO n FROM decision_radar_ingestion_receipts WHERE status='FAILED';
    expected_status:=CASE WHEN n=0 THEN 'VERIFIED' ELSE 'PARTIAL' END;
    BEGIN
        PERFORM pg_temp.br_control_finalize_etfiq_batch_v1(k);
        RAISE EXCEPTION 'P07_BATCH_ROLLBACK';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'P07_BATCH_ROLLBACK' THEN RAISE; END IF;
    END;
    IF EXISTS(SELECT 1 FROM etfiq_fetch_log WHERE receipt_finalized_at IS NOT NULL)
        OR EXISTS(SELECT 1 FROM decision_radar_occurrence_attempts)
    THEN RAISE EXCEPTION 'P07_BATCH_ATOMIC'; END IF;
    outcome:=pg_temp.br_control_finalize_etfiq_batch_v1(k);
    IF outcome->>'status'<>'FINALIZED' OR outcome->>'batch_status'<>expected_status
        OR outcome->>'original_count'<>'61' OR outcome->>'receipts'<>'61'
        OR (outcome->>'failures')::int<>n
        OR (SELECT count(*) FROM decision_radar_occurrence_attempts)<>n
        OR NOT EXISTS(SELECT 1 FROM etfiq_fetch_log WHERE status=expected_status
            AND receipt_finalized_at=finished_at AND jsonb_array_length(page_results->'dispositions')=61)
        OR EXISTS(SELECT 1 FROM decision_radar_global_runs)
    THEN RAISE EXCEPTION 'P07_BATCH_PARITY %',outcome; END IF;
    IF pg_temp.br_control_finalize_etfiq_batch_v1(k)->>'status'<>'ALREADY_FINALIZED'
        OR (SELECT count(*) FROM decision_radar_occurrence_attempts)<>n
    THEN RAISE EXCEPTION 'P07_BATCH_REPLAY'; END IF;
END;
$test$;

ROLLBACK TO SAVEPOINT scenario_partial;
SAVEPOINT scenario_mixed;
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
    SELECT execution_id INTO STRICT eid FROM pg_temp.br_control_execution_v1 WHERE request_id=104;
    outcome:=pg_temp.br_control_finalize_etfiq_transport_failure_v1(eid);
    IF outcome->>'status'<>'NOT_FINALIZED' OR outcome->>'transport_status'<>'PENDING'
        OR pg_temp.br_control_finalize_etfiq_batch_v1(k)->>'status'<>'NOT_FINALIZED'
        OR EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts)
    THEN RAISE EXCEPTION 'P07_PENDING_FINALIZED'; END IF;
    FOR page IN SELECT j FROM jsonb_array_elements(pages) t(j) LOOP
        req:=(page.j->>'request_id')::bigint;
        url:=page.j->>'url';
        SELECT execution_id INTO STRICT eid FROM pg_temp.br_control_execution_v1 WHERE request_id=req;
        html:='<link rel="canonical" href="'||url||'">'||(page.j->>'html')||repeat(' ',10000);
        IF req=104 THEN
            INSERT INTO _http_response VALUES(req,503,false,NULL,t,'synthetic unavailable');
            BEGIN
                PERFORM pg_temp.br_control_finalize_etfiq_transport_failure_v1(eid);
                RAISE EXCEPTION 'P07_FAILURE_ROLLBACK';
            EXCEPTION WHEN raise_exception THEN
                IF SQLERRM<>'P07_FAILURE_ROLLBACK' THEN RAISE; END IF;
            END;
            IF EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts WHERE run_key='AUTO-ETFIQ-PAGE-'||eid)
                OR NOT EXISTS(SELECT 1 FROM pg_temp.br_control_execution_v1
                    WHERE execution_id=eid AND state='REQUESTED')
            THEN RAISE EXCEPTION 'P07_FAILURE_ATOMIC'; END IF;
            outcome:=pg_temp.br_control_finalize_etfiq_transport_failure_v1(eid);
            IF outcome->>'status'<>'FINALIZED_FAILURE' OR outcome->>'reason'<>'RESPONSE_INVALID'
                OR outcome->>'receipts'<>'1' THEN RAISE EXCEPTION 'P07_MIXED_FAILURE'; END IF;
        ELSE
            INSERT INTO _http_response VALUES(req,200,false,NULL,t,html);
            outcome:=pg_temp.br_control_finalize_etfiq_page_v1(eid);
            IF outcome->>'status'<>'FINALIZED' THEN RAISE EXCEPTION 'P07_MIXED_SUCCESS'; END IF;
        END IF;
    END LOOP;
    outcome:=pg_temp.br_control_finalize_etfiq_batch_v1(k);
    IF outcome->>'batch_status'<>'PARTIAL' OR outcome->>'failures'<>'1'
        OR outcome->>'original_count'<>'61' OR outcome->>'receipts'<>'61'
        OR (SELECT count(*) FROM market_observations)<>60
        OR (SELECT count(*) FROM decision_radar_ingestion_receipts)<>61
        OR (SELECT count(*) FROM pg_temp.br_bronze_retrieval_event_v1)<>3
        OR (SELECT count(*) FROM decision_radar_occurrence_attempts)<>1
        OR (SELECT count(*) FROM pg_temp.decision_radar_occurrence_queue_v1(clock_timestamp())
            WHERE status='RESOLVED')<>60
        OR (SELECT count(*) FROM pg_temp.decision_radar_occurrence_queue_v1(clock_timestamp())
            WHERE status='RETRY_WAIT')<>1
    THEN RAISE EXCEPTION 'P07_MIXED_PARITY %',outcome; END IF;
END;
$test$;

ROLLBACK TO SAVEPOINT scenario_mixed;
SAVEPOINT scenario_expired;
-- Synthetic expired four-page transport, no HTTP row, no capture or event.
CREATE TEMP TABLE etfiq_reserved_result(page text PRIMARY KEY,rows int) ON COMMIT DROP;
DO $test$
DECLARE
    t timestamptz:=clock_timestamp()-interval '11 minutes';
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
    FOR page IN SELECT j FROM jsonb_array_elements(pages) t(j) LOOP
        req:=(page.j->>'request_id')::bigint;
        SELECT execution_id INTO STRICT eid FROM pg_temp.br_control_execution_v1 WHERE request_id=req;
        outcome:=pg_temp.br_control_finalize_etfiq_transport_failure_v1(eid);
        IF outcome->>'status'<>'FINALIZED_FAILURE' OR outcome->>'reason'<>'RESPONSE_EXPIRED'
        THEN RAISE EXCEPTION 'P07_TRANSPORT_FINALIZE %',outcome; END IF;
        IF pg_temp.br_control_finalize_etfiq_transport_failure_v1(eid)->>'status'<>'ALREADY_TERMINAL'
        THEN RAISE EXCEPTION 'P07_TRANSPORT_REPLAY'; END IF;
    END LOOP;
    IF (SELECT count(*) FROM decision_radar_ingestion_receipts WHERE status='FAILED')<>61
        OR (SELECT count(*) FROM pg_temp.br_control_execution_v1 WHERE state='FAILED')<>4
        OR EXISTS(SELECT 1 FROM pg_temp.br_bronze_capture_v1)
        OR EXISTS(SELECT 1 FROM pg_temp.br_bronze_retrieval_event_v1)
        OR EXISTS(SELECT 1 FROM market_observations) OR EXISTS(SELECT 1 FROM _http_response)
    THEN RAISE EXCEPTION 'P07_TRANSPORT_FAILURE_PARITY'; END IF;
    outcome:=pg_temp.br_control_finalize_etfiq_batch_v1(k);
    IF outcome->>'status'<>'FINALIZED' OR outcome->>'batch_status'<>'FAILED'
        OR outcome->>'failures'<>'61' OR outcome->>'original_count'<>'61'
        OR (SELECT count(*) FROM decision_radar_occurrence_attempts)<>61
        OR (SELECT count(*) FROM pg_temp.decision_radar_occurrence_queue_v1(clock_timestamp())
            WHERE status='RETRY_WAIT')<>61
        OR EXISTS(SELECT 1 FROM decision_radar_global_runs)
    THEN RAISE EXCEPTION 'P07_TRANSPORT_BATCH %',outcome; END IF;
END;
$test$;

ROLLBACK TO SAVEPOINT scenario_expired;
SAVEPOINT scenario_skipped;
-- Synthetic revoked authority after dispatch: skip targets after timeout, no invented attempts.
CREATE TEMP TABLE etfiq_reserved_result(page text PRIMARY KEY,rows int) ON COMMIT DROP;
DO $test$
DECLARE
    t timestamptz:=clock_timestamp()-interval '11 minutes';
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
    UPDATE market_indicators SET is_enabled=false;
    FOR page IN SELECT j FROM jsonb_array_elements(pages) t(j) LOOP
        req:=(page.j->>'request_id')::bigint;
        SELECT execution_id INTO STRICT eid FROM pg_temp.br_control_execution_v1 WHERE request_id=req;
        outcome:=pg_temp.br_control_finalize_etfiq_transport_failure_v1(eid);
        IF outcome->>'status'<>'FINALIZED_FAILURE' OR outcome->>'reason'<>'RESPONSE_EXPIRED'
            OR outcome->>'receipts'<>'0' THEN RAISE EXCEPTION 'P07_SKIPPED_PAGE'; END IF;
    END LOOP;
    outcome:=pg_temp.br_control_finalize_etfiq_batch_v1(k);
    IF outcome->>'status'<>'FINALIZED' OR outcome->>'batch_status'<>'SKIPPED'
        OR outcome->>'original_count'<>'61' OR outcome->>'receipts'<>'0'
        OR EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts)
        OR EXISTS(SELECT 1 FROM decision_radar_occurrence_attempts)
        OR EXISTS(SELECT 1 FROM market_observations)
        OR EXISTS(SELECT 1 FROM pg_temp.br_bronze_retrieval_event_v1)
        OR (SELECT count(*) FROM pg_temp.decision_radar_occurrence_queue_v1(clock_timestamp())
            WHERE status='BLOCKED')<>61
        OR NOT EXISTS(SELECT 1 FROM etfiq_fetch_log WHERE due_ids='{}'::bigint[]
            AND receipt_finalized_at IS NOT NULL AND jsonb_array_length(page_results->'dispositions')=61)
    THEN RAISE EXCEPTION 'P07_SKIPPED_PARITY %',outcome; END IF;
END;
$test$;

ROLLBACK TO SAVEPOINT scenario_skipped;
