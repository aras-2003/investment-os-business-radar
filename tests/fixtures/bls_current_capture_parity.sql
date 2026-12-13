-- Additional current-source qualification: gap and durable replay.
DO $test$
DECLARE
    body jsonb;
    bytes bytea;
    id uuid;
    second_id uuid;
    actual jsonb;
    before_history bigint;
    before_current bigint;
    bad jsonb;
    rejected boolean;
    stamp timestamptz := statement_timestamp()-interval '1 minute';
BEGIN
    SELECT count(*) INTO before_history FROM investment_os_internal.br_bronze_capture_v1
    WHERE source_profile='BLS_EMP_HISTORY_V1';
    SELECT count(*) INTO before_current FROM investment_os_internal.br_bronze_capture_v1
    WHERE source_profile='BLS_EMP_CURRENT_V1';
    WITH p AS (
        SELECT jsonb_agg(jsonb_build_object('year',y,'period',m,'periodName',nm,
            'value',v,'latest',latest,'footnotes','[]'::jsonb) ORDER BY y DESC,m DESC) j
        FROM (VALUES ('2026','M01','January','100030','true'),
            ('2025','M12','December','100020','false'),
            ('2025','M11','November','100010','false'),
            ('2025','M10','October','100000','false')) t(y,m,nm,v,latest)
    ), u AS (
        SELECT jsonb_build_array(
            jsonb_build_object('year','2026','period','M01','periodName','January','value','4.2',
                'latest','true','footnotes','[]'::jsonb),
            jsonb_build_object('year','2025','period','M10','periodName','October','value','-',
                'footnotes','[{"code":"9"}]'::jsonb)) j
    )
    SELECT jsonb_build_object('status','REQUEST_SUCCEEDED','message','[]'::jsonb,
        'Results',jsonb_build_object('series',jsonb_build_array(
            jsonb_build_object('seriesID','CES0000000001','data',p.j),
            jsonb_build_object('seriesID','LNS14000000','data',u.j)))) INTO body FROM p,u;
    bytes := convert_to(body::text,'UTF8');
    actual := investment_os_internal.br_bronze_bls_parse_current_v1(body::text,DATE '2026-01-31');
    IF jsonb_array_length(actual)<>7 OR actual->6->>'value'<>'4.2'
       OR EXISTS (SELECT 1 FROM jsonb_array_elements(actual) x
           WHERE x->>'code'='DR_RAW_UNEMP_RATE' AND x->>'date'='2025-10-31') THEN
        RAISE EXCEPTION 'CPS_GAP_REPLAY';
    END IF;
    id := investment_os_internal.br_bronze_bls_capture_current_v1(
        bytes,'application/json',stamp,DATE '2026-01-31');
    second_id := investment_os_internal.br_bronze_bls_capture_current_v1(
        bytes,'application/json',stamp+interval '1 second',DATE '2026-01-31');
    IF id IS DISTINCT FROM second_id OR NOT EXISTS (
        SELECT 1 FROM investment_os_internal.br_bronze_capture_v1 c
        WHERE c.capture_id=id AND c.source_profile='BLS_EMP_CURRENT_V1'
          AND c.body=bytes AND c.retrieved_at=stamp AND c.body_sha256=encode(sha256(bytes),'hex'))
       OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1
           WHERE source_profile='BLS_EMP_CURRENT_V1')<>before_current+1
       OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1
           WHERE source_profile='BLS_EMP_HISTORY_V1')<>before_history THEN
        RAISE EXCEPTION 'BLS_CAPTURE_REPLAY';
    END IF;
    FOR bad IN SELECT value FROM jsonb_array_elements(jsonb_build_array(
        jsonb_set(body,'{Results,series,1,data,1,footnotes}','[]'),
        jsonb_set(body,'{Results,series,1,data,0,value}','"-"'),
        jsonb_set(body,'{Results,series,1,data,1,latest}','"true"'),
        jsonb_set(body,'{Results,series,1,data,1,year}','"2024"')
    )) LOOP
        rejected := false;
        BEGIN
            PERFORM investment_os_internal.br_bronze_bls_capture_current_v1(
                convert_to(bad::text,'UTF8'),'application/json',stamp,DATE '2026-01-31');
        EXCEPTION WHEN OTHERS THEN rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'BLS_CAPTURE_BAD_GAP_ACCEPTED'; END IF;
    END LOOP;
    rejected := false;
    BEGIN
        PERFORM investment_os_internal.br_bronze_bls_capture_current_v1(
            bytes,'application/json',stamp-interval '1 second',DATE '2026-01-31');
    EXCEPTION WHEN OTHERS THEN rejected := true;
    END;
    IF NOT rejected OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1
        WHERE source_profile='BLS_EMP_CURRENT_V1')<>before_current+1 THEN
        RAISE EXCEPTION 'BLS_CAPTURE_ORDER_OR_REJECTED_WRITE';
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
        AND (has_function_privilege(oid,
            'investment_os_internal.br_bronze_bls_capture_current_v1(bytea,text,timestamptz,date)','EXECUTE')
        OR has_function_privilege(oid,'investment_os_internal.br_bronze_bls_parse_current_v1(text,date)','EXECUTE')))
    THEN RAISE EXCEPTION 'BLS_CURRENT_ACL'; END IF;
    RAISE NOTICE 'PASS: known CPS gap, 7 values, exact bytes, replay, negative gaps, no history change';
END;
$test$;
