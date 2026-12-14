DO $test$
DECLARE
    prefix text := 'Last Data Received: Dec 11, 2026' || chr(10) || repeat(' ',1000)
        || chr(10) || 'CIK|Company Name|Form Type|Date Filed|File Name' || chr(10)
        || '-----' || chr(10);
    line1 text := '1|Example One|10-K|20261211|edgar/data/1/0000000001-26-000001.txt';
    line2 text := '2|Example Two|10-K/A|20261210|edgar/data/2/0000000001-26-000001.txt';
    body text;
    result jsonb;
    bad text;
    rejected boolean;
BEGIN
    body := prefix || line1 || chr(10) || line2 || chr(10) || line1 || chr(10);
    result := investment_os_internal.br_bronze_sec_decode_daily_index_v1(
        convert_to(body,'UTF8'), DATE '2026-12-11');
    IF result->>'source_rows' <> '3' OR result->>'parsed_rows' <> '3'
        OR result#>>'{rows,0,issuer_cik}' <> '0000000001'
        OR result#>>'{rows,1,issuer_cik}' <> '0000000002'
        OR result#>>'{rows,1,accession}' <> '000000000126000001'
        OR result#>>'{rows,1,filing_date}' <> '2026-12-10'
        OR result#>>'{rows,1,form}' <> '10-K/A'
        OR result->'rows'->0 IS DISTINCT FROM result->'rows'->2 THEN
        RAISE EXCEPTION 'Positive decoder fixture failed';
    END IF;
    IF result IS DISTINCT FROM investment_os_internal.br_bronze_sec_decode_daily_index_v1(
        convert_to(replace(body,chr(10),chr(13)||chr(10)),'UTF8'), DATE '2026-12-11') THEN
        RAISE EXCEPTION 'CRLF parity failed';
    END IF;
    PERFORM set_config('DateStyle','SQL, DMY',true);
    IF result IS DISTINCT FROM investment_os_internal.br_bronze_sec_decode_daily_index_v1(
        convert_to(body,'UTF8'), DATE '2026-12-11') THEN
        RAISE EXCEPTION 'DateStyle parity failed';
    END IF;
    FOREACH bad IN ARRAY ARRAY[
        replace(body,'Dec 11','Dec 10'), replace(body,'-----','bad'),
        body || 'invalid' || chr(10), replace(body,'20261211','20260230'),
        replace(body,'20261211','20261212'), replace(body,'edgar/data/1/','edgar/data/2/'),
        replace(body,'1|Example One','0|Example One'), replace(body,'CIK|','WRONG|'),
        prefix, 'short'
    ] LOOP
        rejected := false;
        BEGIN
            PERFORM investment_os_internal.br_bronze_sec_decode_daily_index_v1(
                convert_to(bad,'UTF8'), DATE '2026-12-11');
        EXCEPTION WHEN OTHERS THEN
            rejected := true;
        END;
        IF NOT rejected THEN
            RAISE EXCEPTION 'Negative decoder fixture accepted';
        END IF;
    END LOOP;
    rejected := false;
    BEGIN
        PERFORM investment_os_internal.br_bronze_sec_decode_daily_index_v1(
            decode('ff','hex') || convert_to(body,'UTF8'), DATE '2026-12-11');
    EXCEPTION WHEN OTHERS THEN
        rejected := true;
    END;
    IF NOT rejected THEN
        RAISE EXCEPTION 'Invalid UTF8 accepted';
    END IF;
    IF has_function_privilege('anon',
        'investment_os_internal.br_bronze_sec_decode_daily_index_v1(bytea,date)','EXECUTE')
        OR has_function_privilege('authenticated',
        'investment_os_internal.br_bronze_sec_decode_daily_index_v1(bytea,date)','EXECUTE')
        OR has_function_privilege('service_role',
        'investment_os_internal.br_bronze_sec_decode_daily_index_v1(bytea,date)','EXECUTE') THEN
        RAISE EXCEPTION 'Unexpected client ACL';
    END IF;
END
$test$;
