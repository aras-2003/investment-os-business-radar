-- Synthetic BLS response, independent expected results and fail-closed tests.
DO $$
DECLARE
    body jsonb;
    actual jsonb;
    bad jsonb;
    rejected boolean;
    matched int;
    total int;
BEGIN
    WITH series AS (
        SELECT 'CES0000000001' AS sid,
            jsonb_agg(jsonb_build_object('year', '2025', 'period', m, 'periodName', month_name,
                'value', v, 'latest', latest, 'footnotes', '[]'::jsonb) ORDER BY m DESC) AS data
        FROM (VALUES
            ('M04', 'April', '100050', 'true'),
            ('M03', 'March', '100100', 'false'),
            ('M02', 'February', '100000', 'false'),
            ('M01', 'January', '99980', 'false')
        ) t(m, month_name, v, latest)
        UNION ALL
        SELECT 'LNS14000000', jsonb_build_array(jsonb_build_object('year', '2025', 'period', 'M04',
            'periodName', 'April', 'value', '4.2', 'latest', 'true', 'footnotes', '[]'::jsonb))
    )
    SELECT jsonb_build_object('status', 'REQUEST_SUCCEEDED', 'message', '[]'::jsonb,
        'Results', jsonb_build_object('series', jsonb_agg(jsonb_build_object('seriesID', sid, 'data', data)
            ORDER BY sid)))
    INTO body
    FROM series;
    actual := investment_os_internal.br_bronze_bls_parse_current_v1(body::text, date '2025-04-30');
    WITH expected(code, d, val, unit) AS (
        VALUES
            ('DR_RAW_PAYROLL_LEVEL', '2025-04-30', 100050::numeric, 'THOUSAND_PERSONS'),
            ('DR_RAW_PAYROLL_CHANGE', '2025-04-30', -50::numeric, 'THOUSAND_PERSONS'),
            ('DR_RAW_PAYROLL_LEVEL', '2025-03-31', 100100::numeric, 'THOUSAND_PERSONS'),
            ('DR_RAW_PAYROLL_CHANGE', '2025-03-31', 100::numeric, 'THOUSAND_PERSONS'),
            ('DR_RAW_PAYROLL_LEVEL', '2025-02-28', 100000::numeric, 'THOUSAND_PERSONS'),
            ('DR_RAW_PAYROLL_CHANGE', '2025-02-28', 20::numeric, 'THOUSAND_PERSONS'),
            ('DR_RAW_UNEMP_RATE', '2025-04-30', 4.2::numeric, 'PERCENT')
    )
    SELECT count(*) INTO matched
    FROM expected e JOIN jsonb_array_elements(actual) a
        ON a ->> 'code' = e.code AND a ->> 'date' = e.d
        AND (a ->> 'value')::numeric = e.val AND a ->> 'unit' = e.unit;
    IF jsonb_array_length(actual) <> 7 OR matched <> 7 THEN
        RAISE EXCEPTION 'BLS positive replay mismatch';
    END IF;
    IF actual IS DISTINCT FROM investment_os_internal.br_bronze_bls_parse_current_v1(body::text, date '2025-04-30')
        OR actual -> 1 ->> 'prior_month' <> '2025-03-31'
        OR actual -> 1 ->> 'derived_from_same_response' <> 'true' THEN
        RAISE EXCEPTION 'BLS determinism or revision provenance mismatch';
    END IF;
    total := 0;
    FOR bad IN SELECT value FROM jsonb_array_elements(jsonb_build_array(
        jsonb_set(body, '{status}', '"REQUEST_FAILED"'),
        jsonb_set(body, '{message}', '["unexpected message"]'),
        jsonb_set(body, '{Results,series,0,seriesID}', '"UNAPPROVED"'),
        jsonb_set(body, '{Results,series,1,seriesID}', '"CES0000000001"'),
        jsonb_set(body, '{Results,series,0,data,0,latest}', '"false"'),
        jsonb_set(body, '{Results,series,0,data,1,period}', '"M04"'),
        jsonb_set(body, '{Results,series,0,data,0,value}', '"100050.1"'),
        jsonb_set(body, '{Results,series,1,data,0,value}', '"101"'),
        jsonb_set(body, '{Results,series,0,data,0,year}', '"2026"'),
        jsonb_set(body, '{Results,series,0,data,0,periodName}', '"May"'),
        body #- '{Results,series,0,data,3}',
        body #- '{Results,series,1}'
    )) LOOP
        rejected := false;
        BEGIN
            PERFORM investment_os_internal.br_bronze_bls_parse_current_v1(bad::text, date '2025-04-30');
        EXCEPTION WHEN OTHERS THEN
            rejected := true;
        END;
        IF NOT rejected THEN
            RAISE EXCEPTION 'Invalid BLS response accepted (case %)', total + 1;
        END IF;
        total := total + 1;
    END LOOP;
    IF total <> 12 THEN
        RAISE EXCEPTION 'BLS negative test inventory incomplete';
    END IF;
    IF has_function_privilege('anon',
            'investment_os_internal.br_bronze_bls_parse_current_v1(text,date)', 'EXECUTE')
        OR has_function_privilege('authenticated',
            'investment_os_internal.br_bronze_bls_parse_current_v1(text,date)', 'EXECUTE')
        OR has_function_privilege('service_role',
            'investment_os_internal.br_bronze_bls_parse_current_v1(text,date)', 'EXECUTE') THEN
        RAISE EXCEPTION 'BLS parser exposed to API role';
    END IF;
    RAISE NOTICE 'PASS: 7 observations, deterministic replay, 12 rejection cases and API ACL';
END
$$;
