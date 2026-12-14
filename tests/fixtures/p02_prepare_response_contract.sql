-- Synthetic HTML and transport identifiers; load actual legacy parser definitions separately.
DO $test$
DECLARE
    t timestamptz:=clock_timestamp()-interval '1 minute';
    d date:=(t AT TIME ZONE 'America/New_York')::date-1;
    u text:='https://etfiq.com/funds/spy/technical/';
    k text:='AUTO-ETFIQ-20261213-0800';
    html text;
    result jsonb;
BEGIN
    html:='<link rel="canonical" href="'||u||'"><script>{"dateModified":"'||d||'"}</script>'
        ||'<div aria-label="SPY daily chart, 200 days to '||to_char(d,'Mon DD, YYYY')
        ||': close, adjusted for distributions, 102.5, 50-day average 101, 200-day average 100"></div>'
        ||'<tr data-tz-ma="SMA 200" data-tz-v="100"><span>+2.5%</span></tr>'||repeat(' ',10000);
    INSERT INTO etfiq_fetch_log VALUES(k,'DUE','REQUESTED',t,t,
        jsonb_build_array(jsonb_build_object('kind','SPY','url',u,'request_id',101)),
        ARRAY[7]::bigint[],ARRAY[7]::bigint[]);
    INSERT INTO market_indicators VALUES('DR_EQ_SPY_MA200_DISTANCE',true);
    INSERT INTO market_source_candidates VALUES(
        'DR_EQ_SPY_MA200_DISTANCE','ETFIQ computed metrics','APPROVED',0,u);
    INSERT INTO decision_radar_source_occurrences VALUES(7,'DR_EQ_SPY_MA200_DISTANCE',d,'ETFIQ_COMPUTED',
        'ETFIQ computed metrics',ARRAY[d],'ETFIQ '||d::text,'GLOBAL',
        t-interval '1 hour',t-interval '1 hour',t-interval '1 hour');
    INSERT INTO etfiq_queue VALUES(7,'DUE',t-interval '1 hour');
    result:=pg_temp.br_bronze_etfiq_prepare_response_v1(k,101);
    IF result->>'status'<>'PENDING' THEN RAISE EXCEPTION 'TEST_PENDING %',result->>'status'; END IF;
    INSERT INTO _http_response VALUES(101,200,false,NULL,t,html);
    result:=pg_temp.br_bronze_etfiq_prepare_response_v1(k,101);
    IF result->>'status'<>'PREPARED' OR result#>>'{envelope,rows,0,value}'<>'2.5'
        OR result#>>'{targets,0,occurrence_id}'<>'7'
        OR result#>>'{envelope,response_sha256}' IS DISTINCT FROM encode(sha256(convert_to(html,'UTF8')),'hex')
        OR result#>'{evidence,body_retained}' IS DISTINCT FROM 'false'::jsonb
        OR result::text LIKE '%adjusted for distributions,%'
    THEN RAISE EXCEPTION 'TEST_PREPARE %',result->>'status'; END IF;
    UPDATE _http_response SET content=replace(html,'+2.5%','+3.5%');
    result:=pg_temp.br_bronze_etfiq_prepare_response_v1(k,101);
    IF result->>'status'<>'ADAPTER_REJECTED' THEN RAISE EXCEPTION 'TEST_PARSER'; END IF;
    UPDATE _http_response SET content=html,status_code=503;
    IF pg_temp.br_bronze_etfiq_prepare_response_v1(k,101)->>'status'<>'RESPONSE_INVALID'
    THEN RAISE EXCEPTION 'TEST_HTTP'; END IF;
    UPDATE _http_response SET status_code=200;
    UPDATE market_source_candidates SET automation_status='REVOKED';
    IF pg_temp.br_bronze_etfiq_prepare_response_v1(k,101)->>'status'<>'NO_ELIGIBLE_TARGETS'
    THEN RAISE EXCEPTION 'TEST_REVOKED'; END IF;
    UPDATE market_source_candidates SET automation_status='APPROVED';
    UPDATE etfiq_fetch_log SET dispatched_at=t-interval '11 minutes',slot_at=t-interval '11 minutes';
    IF pg_temp.br_bronze_etfiq_prepare_response_v1(k,101)->>'status'<>'RESPONSE_EXPIRED'
    THEN RAISE EXCEPTION 'TEST_EXPIRY'; END IF;
    -- A valid response created within the old dispatch window must still expire.
    UPDATE _http_response SET created=t-interval '10 minutes';
    IF pg_temp.br_bronze_etfiq_prepare_response_v1(k,101)->>'status'<>'RESPONSE_EXPIRED'
    THEN RAISE EXCEPTION 'TEST_AVAILABLE_LATE_RESPONSE'; END IF;
    DELETE FROM _http_response;
    IF pg_temp.br_bronze_etfiq_prepare_response_v1(k,101)->>'status'<>'RESPONSE_EXPIRED'
    THEN RAISE EXCEPTION 'TEST_MISSING_LATE_RESPONSE'; END IF;
    IF has_function_privilege('anon','pg_temp.br_bronze_etfiq_prepare_response_v1(text,bigint)','EXECUTE')
        OR has_function_privilege('authenticated','pg_temp.br_bronze_etfiq_prepare_response_v1(text,bigint)','EXECUTE')
        OR has_function_privilege('service_role','pg_temp.br_bronze_etfiq_prepare_response_v1(text,bigint)','EXECUTE')
    THEN RAISE EXCEPTION 'TEST_ACL'; END IF;
END;
$test$;
SELECT 'PASS' AS transport_fixture;
