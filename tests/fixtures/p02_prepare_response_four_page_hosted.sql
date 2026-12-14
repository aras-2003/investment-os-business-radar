-- Hosted TEST only. Load synthetic relation fixture before its parser doubles,
-- actual catalog parser definitions after verifying private digests,
-- then the three admitted pure helpers and exact preparation adapter.
-- Rebind only to pg_temp; execute in one transaction and ROLLBACK.
-- Synthetic HTML and request identities; no external calls or durable writes.
CREATE TEMP TABLE etfiq_composition_result(
    page text PRIMARY KEY,rows int,targets int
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
    i bigint:=0;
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
        INSERT INTO market_source_candidates(
            indicator_code,provider,source_url,automation_status,access_cost_pln)
        VALUES(page.code,'ETFIQ computed metrics',page.u,'APPROVED',0);
        INSERT INTO decision_radar_source_occurrences VALUES(
            i,page.code,page.v,'ETFIQ_COMPUTED','ETFIQ computed metrics',ARRAY[page.v],
            'ETFIQ '||page.v::text,'GLOBAL',t-interval '1 hour',t-interval '1 hour',t-interval '1 hour');
        INSERT INTO etfiq_queue VALUES(i,'DUE',t-interval '1 hour');
    END LOOP;
    SELECT array_agg(occurrence_id ORDER BY occurrence_id) INTO ids FROM decision_radar_source_occurrences;
    INSERT INTO etfiq_fetch_log VALUES(k,'DUE','REQUESTED',t,t,
        (SELECT jsonb_agg(j-'html') FROM jsonb_array_elements(pages) t(j)),ids,ids);
    FOR page IN SELECT j FROM jsonb_array_elements(pages) t(j) LOOP
        req:=(page.j->>'request_id')::bigint;
        url:=page.j->>'url';
        html:='<link rel="canonical" href="'||url||'">'||(page.j->>'html')||repeat(' ',10000);
        INSERT INTO _http_response VALUES(req,200,false,NULL,t,html);
        response:=pg_temp.br_bronze_etfiq_prepare_response_v1(k,req);
        IF response->>'status' IS DISTINCT FROM 'PREPARED' OR response->'errors'<>'{}'::jsonb
            OR response#>>'{envelope,response_sha256}' IS DISTINCT FROM encode(sha256(convert_to(html,'UTF8')),'hex')
        THEN RAISE EXCEPTION 'COMPOSITION_PREPARE % %',page.j->>'kind',response->>'status'; END IF;
        IF EXISTS (
            SELECT 1 FROM jsonb_array_elements(response#>'{envelope,rows}') x
            WHERE (x->>'date')::date<>CASE WHEN x->>'code' LIKE '%FLOW%' THEN fd ELSE d END
                OR (x->>'value')::numeric<>CASE WHEN x->>'code' LIKE '%FLOW%' THEN 1.2 ELSE 2.5 END
                OR NOT EXISTS (SELECT 1 FROM decision_radar_source_occurrences o
                    WHERE o.indicator_code=x->>'code' AND o.source_date=(x->>'date')::date
                        AND o.occurrence_id IN (
                            SELECT (z->>'occurrence_id')::bigint FROM jsonb_array_elements(response->'targets') z))
        ) THEN RAISE EXCEPTION 'PREPARE_VALUE_OR_SCOPE_PARITY'; END IF;
        IF jsonb_array_length(response#>'{envelope,rows}') <>
            jsonb_array_length(response->'targets') THEN RAISE EXCEPTION 'PREPARE_TARGET_COUNT'; END IF;
        INSERT INTO etfiq_composition_result VALUES(page.j->>'kind',
            jsonb_array_length(response#>'{envelope,rows}'),jsonb_array_length(response->'targets'));
    END LOOP;
    IF (SELECT sum(rows) FROM etfiq_composition_result)<>61
        OR (SELECT count(*) FROM etfiq_composition_result)<>4
    THEN RAISE EXCEPTION 'PREPARE_COMPOSITION_PARITY'; END IF;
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
    -- Available responses are expired after the approved hard cutoff.
    UPDATE etfiq_fetch_log SET dispatched_at=t-interval '11 minutes',slot_at=t-interval '11 minutes';
    UPDATE _http_response SET created=t-interval '10 minutes';
    FOR page IN SELECT j FROM jsonb_array_elements(pages) t(j) LOOP
        IF pg_temp.br_bronze_etfiq_prepare_response_v1(k,(page.j->>'request_id')::bigint)
            ->>'status'<>'RESPONSE_EXPIRED' THEN RAISE EXCEPTION 'PREPARE_LATE_AVAILABLE'; END IF;
    END LOOP;
END;
$test$;
SELECT jsonb_agg(to_jsonb(r) ORDER BY page) AS pages FROM etfiq_composition_result r;
