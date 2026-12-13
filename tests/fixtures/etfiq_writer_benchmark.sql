-- Synthetic full 61-code reserved transport-to-Silver composition; actual queue, Gold and parser definitions
-- loaded separately.
CREATE TEMP TABLE etfiq_reserved_result(page text PRIMARY KEY,rows int) ON COMMIT DROP;
CREATE FUNCTION pg_temp.etfiq_bench(p_extra int) RETURNS jsonb LANGUAGE plpgsql AS $test$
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
    start_at timestamptz:=clock_timestamp();
    page_at timestamptz;
    replay_at timestamptz;
    timings jsonb:='[]';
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
    END LOOP;
    INSERT INTO decision_radar_source_occurrences
    SELECT 61+g,o.source_group,o.indicator_code,o.source_provider,
        o.source_date-(1+(g-1)/61),ARRAY[o.source_date-(1+(g-1)/61)],
        'ETFIQ '||(o.source_date-(1+(g-1)/61))::text,o.scope_kind,
        o.registered_at,o.ready_after,o.first_slot
    FROM generate_series(1,p_extra) g
    JOIN decision_radar_source_occurrences o ON o.occurrence_id=1+(g-1)%61;
    SELECT array_agg(occurrence_id ORDER BY occurrence_id) INTO ids FROM decision_radar_source_occurrences;
    INSERT INTO etfiq_fetch_log VALUES(k,'DUE','REQUESTED',t,t,
        (SELECT jsonb_agg(j-'html') FROM jsonb_array_elements(pages) t(j)),ids,NULL);
    FOR page IN SELECT j FROM jsonb_array_elements(pages) t(j) LOOP
        req:=(page.j->>'request_id')::bigint;
        url:=page.j->>'url';
        SELECT execution_id INTO STRICT eid FROM investment_os_internal.br_control_execution_v1 WHERE request_id=req;
        html:='<link rel="canonical" href="'||url||'">'||(page.j->>'html')||repeat(' ',10000);
        INSERT INTO _http_response VALUES(req,200,false,NULL,t,html);
        page_at:=clock_timestamp();
        IF req=104 THEN
            BEGIN
                response:=investment_os_internal.br_bronze_etfiq_capture_reserved_v1(eid);
                outcome:=investment_os_internal.br_silver_etfiq_write_event_v1(eid,response->'targets');
                RAISE EXCEPTION 'SILVER_ROLLBACK_PROBE';
            EXCEPTION WHEN raise_exception THEN
                IF SQLERRM<>'SILVER_ROLLBACK_PROBE' THEN RAISE; END IF;
            END;
            IF EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=eid)
                OR EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_capture_v1 WHERE source_url=url)
                OR EXISTS(SELECT 1 FROM market_observations WHERE source_url=url)
                OR EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts WHERE source_url=url)
            THEN RAISE EXCEPTION 'SILVER_ATOMIC_ROLLBACK'; END IF;
        END IF;
        response:=investment_os_internal.br_bronze_etfiq_capture_reserved_v1(eid);
        IF response->>'status' IS DISTINCT FROM 'CAPTURED' OR response->'errors'<>'{}'::jsonb
            OR response#>>'{envelope,response_sha256}' IS DISTINCT FROM encode(sha256(convert_to(html,'UTF8')),'hex')
        THEN RAISE EXCEPTION 'SILVER_CAPTURE'; END IF;
        outcome:=investment_os_internal.br_silver_etfiq_write_event_v1(eid,response->'targets');
        IF (outcome->>'inserted')::int<>jsonb_array_length(response#>'{envelope,rows}')
            OR (outcome->>'saved')::int<>jsonb_array_length(response#>'{envelope,rows}')
        THEN RAISE EXCEPTION 'SILVER_WRITE'; END IF;
        UPDATE investment_os_internal.br_control_execution_v1 SET state='SUCCEEDED',finished_at=clock_timestamp(),
            result_ref=(response->>'capture_id')::uuid WHERE execution_id=eid;
        timings:=timings||jsonb_build_array(jsonb_build_object('page',page.j->>'kind','publication_ms',
            round(extract(epoch from (clock_timestamp()-page_at))*1000,3)));
        DELETE FROM _http_response WHERE id=req;
        replay_at:=clock_timestamp();
        replay:=investment_os_internal.br_bronze_etfiq_capture_reserved_v1(eid);
        IF replay->>'status'<>'ALREADY_RECORDED' OR replay->'envelope' IS DISTINCT FROM response->'envelope'
        THEN RAISE EXCEPTION 'SILVER_CAPTURE_REPLAY'; END IF;
        replay:=investment_os_internal.br_silver_etfiq_write_event_v1(eid,response->'targets');
        IF replay->>'status'<>'ALREADY_RECORDED' OR replay->>'inserted'<>'0'
        THEN RAISE EXCEPTION 'SILVER_RECEIPT_REPLAY'; END IF;
        timings:=timings||jsonb_build_array(jsonb_build_object('page',page.j->>'kind','replay_ms',round(extract(epoch
            from (clock_timestamp()-replay_at))*1000,3)));
        INSERT INTO etfiq_reserved_result VALUES(page.j->>'kind',jsonb_array_length(response#>'{envelope,rows}'));
    END LOOP;
    IF (SELECT count(*) FROM market_observations)<>61
        OR (SELECT count(*) FROM decision_radar_ingestion_receipts)<>61
        OR (SELECT count(*) FROM public.decision_radar_occurrence_queue_v1(clock_timestamp()) WHERE
            status='RESOLVED')<>61
        OR (SELECT count(*) FROM investment_os_internal.br_control_execution_v1 WHERE state='SUCCEEDED')<>4
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>4
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>4
        OR EXISTS(SELECT 1 FROM market_observations
            WHERE observation_date<>CASE WHEN indicator_code LIKE '%FLOW%' THEN fd ELSE d END
                OR observed_value<>CASE WHEN indicator_code LIKE '%FLOW%' THEN 1.2 ELSE 2.5 END
                OR NOT public.decision_radar_global_input_valid_v1(observation_id,clock_timestamp()))
        OR EXISTS(SELECT 1 FROM decision_radar_ingestion_receipts WHERE notes?'group_payload')
    THEN RAISE EXCEPTION 'SILVER_FULL_PARITY'; END IF;
    IF (SELECT count(*) FROM public.decision_radar_occurrence_queue_v1(clock_timestamp()) WHERE status='DUE')<>p_extra
        THEN RAISE EXCEPTION 'BACKLOG_PARITY'; END IF;
    RETURN jsonb_build_object('targets',cardinality(ids),'deferred',p_extra,'facts',61,'receipts',61,'total_ms',
        round(extract(epoch from(clock_timestamp()-start_at))*1000,3),'pages',timings);
END;
$test$;

CREATE TEMP TABLE measurements(result jsonb) ON COMMIT DROP;
DO $$DECLARE x jsonb; extra int; BEGIN
FOREACH extra IN ARRAY ARRAY[0,0,451] LOOP
  BEGIN x:=pg_temp.etfiq_bench(extra); RAISE EXCEPTION 'BENCH_ROLLBACK'; EXCEPTION WHEN raise_exception THEN IF
      SQLERRM<>'BENCH_ROLLBACK' THEN RAISE; END IF; END;
  INSERT INTO measurements VALUES(x);
END LOOP;
END$$;
SELECT 'PASS' AS status,jsonb_agg(result) AS measurements,(SELECT count(*) FROM market_observations) AS after_rollback
    FROM measurements;
