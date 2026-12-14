-- Synthetic full 61-code reserved transport composition; actual parser definitions loaded separately.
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
        INSERT INTO market_indicators VALUES(page.code,true);
        INSERT INTO market_source_candidates VALUES(page.code,'ETFIQ computed metrics','APPROVED',0,page.u);
        INSERT INTO decision_radar_source_occurrences VALUES(
            i,page.code,page.v,'ETFIQ_COMPUTED','ETFIQ computed metrics',ARRAY[page.v],
            'ETFIQ '||page.v::text,'GLOBAL',t-interval '1 hour',t-interval '1 hour',t-interval '1 hour');
        INSERT INTO etfiq_queue VALUES(i,'DUE',t-interval '1 hour');
    END LOOP;
    SELECT array_agg(occurrence_id ORDER BY occurrence_id) INTO ids FROM decision_radar_source_occurrences;
    INSERT INTO etfiq_fetch_log VALUES(k,'DUE','REQUESTED',t,t,
        (SELECT jsonb_agg(j-'html') FROM jsonb_array_elements(pages) t(j)),ids,NULL);
    FOR page IN SELECT j FROM jsonb_array_elements(pages) t(j) LOOP
        req:=(page.j->>'request_id')::bigint;
        url:=page.j->>'url';
        SELECT execution_id INTO STRICT eid FROM investment_os_internal.br_control_execution_v1 WHERE request_id=req;
        IF investment_os_internal.br_bronze_etfiq_capture_reserved_v1(eid)->>'status'<>'PENDING'
        THEN RAISE EXCEPTION 'RESERVED_PENDING'; END IF;
        html:='<link rel="canonical" href="'||url||'">'||(page.j->>'html')||repeat(' ',10000);
        INSERT INTO _http_response VALUES(req,200,false,NULL,t,html);
        IF req=104 THEN
            UPDATE _http_response SET status_code=503 WHERE id=req;
            IF investment_os_internal.br_bronze_etfiq_capture_reserved_v1(eid)->>'status'<>'RESPONSE_INVALID'
            THEN RAISE EXCEPTION 'RESERVED_HTTP'; END IF;
            UPDATE _http_response SET status_code=200 WHERE id=req;
            UPDATE market_source_candidates SET automation_status='REVOKED'
            WHERE indicator_code='DR_EQ_SPY_MA200_DISTANCE';
            IF investment_os_internal.br_bronze_etfiq_capture_reserved_v1(eid)->>'status'<>'NO_ELIGIBLE_TARGETS'
            THEN RAISE EXCEPTION 'RESERVED_REVOKED'; END IF;
            UPDATE market_source_candidates SET automation_status='APPROVED';
            BEGIN
                PERFORM investment_os_internal.br_bronze_etfiq_capture_reserved_v1(eid);
                RAISE EXCEPTION 'RESERVED_ROLLBACK_PROBE';
            EXCEPTION WHEN raise_exception THEN
                IF SQLERRM<>'RESERVED_ROLLBACK_PROBE' THEN RAISE; END IF;
            END;
            IF EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=eid)
                OR EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_capture_v1 WHERE source_url=url)
            THEN RAISE EXCEPTION 'RESERVED_ROLLBACK'; END IF;
        END IF;
        response:=investment_os_internal.br_bronze_etfiq_capture_reserved_v1(eid);
        IF response->>'status' IS DISTINCT FROM 'CAPTURED' OR response->'errors'<>'{}'::jsonb
            OR response#>>'{envelope,response_sha256}' IS DISTINCT FROM encode(sha256(convert_to(html,'UTF8')),'hex')
            OR jsonb_array_length(response->'targets')<>jsonb_array_length(response#>'{envelope,rows}')
        THEN RAISE EXCEPTION 'RESERVED_CAPTURE % %',page.j->>'kind',response->>'status'; END IF;
        IF req=104 THEN
            BEGIN
                UPDATE investment_os_internal.br_bronze_retrieval_event_v1
                SET response_hash_basis='ORIGINAL_HTTP_BYTES' WHERE execution_id=eid;
                PERFORM investment_os_internal.br_bronze_etfiq_capture_reserved_v1(eid);
                RAISE EXCEPTION 'UNEXPECTED_REPLAY_BASIS';
            EXCEPTION WHEN raise_exception THEN
                IF SQLERRM<>'ETFIQ_RESERVED_REPLAY' THEN RAISE; END IF;
            END;
        END IF;
        DELETE FROM _http_response WHERE id=req;
        replay:=investment_os_internal.br_bronze_etfiq_capture_reserved_v1(eid);
        IF replay->>'status'<>'ALREADY_RECORDED' OR replay->>'capture_id' IS DISTINCT FROM response->>'capture_id'
            OR replay->'envelope' IS DISTINCT FROM response->'envelope'
        THEN RAISE EXCEPTION 'RESERVED_REPLAY'; END IF;
        INSERT INTO etfiq_reserved_result VALUES(page.j->>'kind',jsonb_array_length(response#>'{envelope,rows}'));
    END LOOP;
    BEGIN
        UPDATE etfiq_fetch_log SET original_due_ids=original_due_ids[1:60],due_ids=due_ids[1:60];
        PERFORM investment_os_internal.br_bronze_etfiq_capture_reserved_v1(eid);
        RAISE EXCEPTION 'UNEXPECTED_TRUNCATED_SCOPE';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'ETFIQ_RESERVED_SCOPE' THEN RAISE; END IF;
    END;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>4
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>4
        OR (SELECT sum(rows) FROM etfiq_reserved_result)<>61
        OR has_function_privilege('service_role',
            'investment_os_internal.br_bronze_etfiq_capture_reserved_v1(uuid)','EXECUTE')
    THEN RAISE EXCEPTION 'RESERVED_PARITY'; END IF;
END;
$test$;
