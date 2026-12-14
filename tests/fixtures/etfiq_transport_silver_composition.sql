-- Synthetic transport-to-Silver composition. Not the production finalizer.
-- Requires the isolated writer dependency fixtures and exact live legacy parsers.
CREATE TEMP TABLE etfiq_fetch_log(
    run_key text PRIMARY KEY,mode text,status text,slot_at timestamptz,
    dispatched_at timestamptz,requests jsonb,due_ids bigint[],original_due_ids bigint[]
) ON COMMIT DROP;
CREATE TEMP TABLE _http_response(
    id bigint PRIMARY KEY,status_code int,timed_out bool,error_msg text,
    created timestamptz,content text
) ON COMMIT DROP;
CREATE TEMP TABLE etfiq_composition_result(
    page text PRIMARY KEY,rows int,written int,replayed int
) ON COMMIT DROP;
DO $test$
DECLARE
    t timestamptz:=clock_timestamp()-interval '1 minute';
    d date:=(t AT TIME ZONE 'America/New_York')::date-1;
    fd date:=d-1;
    k text:='AUTO-ETFIQ-20261213-0800';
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
        INSERT INTO market_source_candidates VALUES(page.code,'ETFIQ computed metrics',page.u,'APPROVED',0);
        INSERT INTO decision_radar_source_occurrences VALUES(
            i,'ETFIQ_COMPUTED',page.code,'ETFIQ computed metrics',page.v,ARRAY[page.v],
            'ETFIQ '||page.v::text,'GLOBAL',t-interval '1 hour',t-interval '1 hour',t-interval '1 hour');
        INSERT INTO etfiq_test_queue VALUES(i,'DUE',t-interval '1 hour');
    END LOOP;
    SELECT array_agg(occurrence_id ORDER BY occurrence_id) INTO ids FROM decision_radar_source_occurrences;
    INSERT INTO etfiq_fetch_log VALUES(k,'DUE','REQUESTED',t,t,
        (SELECT jsonb_agg(j-'html') FROM jsonb_array_elements(pages) t(j)),ids,ids);
    FOR page IN SELECT j FROM jsonb_array_elements(pages) t(j) LOOP
        req:=(page.j->>'request_id')::bigint;
        url:=page.j->>'url';
        html:='<link rel="canonical" href="'||url||'">'||(page.j->>'html')||repeat(' ',10000);
        INSERT INTO _http_response VALUES(req,200,false,NULL,t,html);
        eid:=gen_random_uuid();
        INSERT INTO pg_temp.br_control_execution_v1(
            execution_id,request_id,transport_kind,state,requested_at,expires_at)
        VALUES(eid,req,'DIRECT_ETFIQ_PAGE','REQUESTED',t,t+interval '10 minutes');
        response:=pg_temp.br_bronze_etfiq_prepare_response_v1(k,req);
        IF response->>'status' IS DISTINCT FROM 'PREPARED' OR response->'errors'<>'{}'::jsonb
            OR response#>>'{envelope,response_sha256}' IS DISTINCT FROM encode(sha256(convert_to(html,'UTF8')),'hex')
        THEN RAISE EXCEPTION 'COMPOSITION_PREPARE % %',page.j->>'kind',response->>'status'; END IF;
        cutoff:=(response->>'retrieved_at')::timestamptz;
        cap:=pg_temp.br_bronze_etfiq_store_computed_v1(response->'envelope',cutoff);
        PERFORM pg_temp.br_bronze_record_retrieval_event_v1(
            eid,req,(cap->>'capture_id')::uuid,cap->>'response_sha256',cutoff);
        outcome:=pg_temp.br_silver_etfiq_write_event_v1(eid,response->'targets');
        IF (outcome->>'inserted')::int<>jsonb_array_length(response#>'{envelope,rows}')
        THEN RAISE EXCEPTION 'COMPOSITION_WRITE'; END IF;
        replay:=pg_temp.br_silver_etfiq_write_event_v1(eid,response->'targets');
        IF replay->>'status'<>'ALREADY_RECORDED' OR replay->>'inserted'<>'0'
        THEN RAISE EXCEPTION 'COMPOSITION_REPLAY'; END IF;
        INSERT INTO etfiq_composition_result VALUES(page.j->>'kind',
            jsonb_array_length(response#>'{envelope,rows}'),(outcome->>'inserted')::int,
            (replay->>'inserted')::int);
    END LOOP;
    IF (SELECT count(*) FROM market_observations)<>61
        OR (SELECT count(*) FROM decision_radar_ingestion_receipts)<>61
        OR EXISTS(SELECT 1 FROM market_observations
            WHERE observation_date<>CASE WHEN indicator_code LIKE '%FLOW%' THEN fd ELSE d END
                OR observed_value<>CASE WHEN indicator_code LIKE '%FLOW%' THEN 1.2 ELSE 2.5 END
                OR NOT pg_temp.decision_radar_global_input_valid_v1(observation_id,clock_timestamp()))
        OR EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts WHERE notes?'group_payload')
    THEN RAISE EXCEPTION 'COMPOSITION_PARITY'; END IF;
    -- Independent parser failure: price remains valid if a sector flow cell is corrupted.
    UPDATE _http_response SET content=replace(content,'data-with-flow="4"','data-with-flow="0"') WHERE id=101;
    response:=pg_temp.br_bronze_etfiq_prepare_response_v1(k,101);
    IF response->>'status'<>'PREPARED' OR response#>>'{errors,FLOW}'<>'INVALID_SCHEMA'
        OR jsonb_array_length(response#>'{envelope,rows}')<>33
    THEN RAISE EXCEPTION 'COMPOSITION_FLOW_PARTIAL'; END IF;
    UPDATE _http_response SET content=replace(replace(content,'data-with-flow="0"','data-with-flow="4"'),
        'data-median="2.5"','data-median="9.5"') WHERE id=101;
    response:=pg_temp.br_bronze_etfiq_prepare_response_v1(k,101);
    IF response->>'status'<>'PREPARED' OR response#>>'{errors,PRICE}'<>'INVALID_SCHEMA'
        OR jsonb_array_length(response#>'{envelope,rows}')<>22
    THEN RAISE EXCEPTION 'COMPOSITION_PRICE_PARTIAL'; END IF;
END;
$test$;
SELECT jsonb_agg(to_jsonb(r) ORDER BY page) AS pages FROM etfiq_composition_result r;
