-- Hosted TEST: execute after exact three functions are available in isolated transaction.
DO $test$
DECLARE
    body text := 'Last Data Received: Dec 11, 2026' || chr(10) || repeat(' ',1000)
        || chr(10) || 'CIK|Company Name|Form Type|Date Filed|File Name' || chr(10)
        || '-----' || chr(10)
        || '1|Example One|10-K|20261211|edgar/data/1/0000000001-26-000001.txt' || chr(10)
        || '2|Example Two|10-K/A|20261211|edgar/data/2/0000000001-26-000001.txt' || chr(10)
        || '3|Outside Scope|8-K|20261211|edgar/data/3/0000000003-26-000002.txt' || chr(10);
    d date := DATE '2026-12-11';
    dispatched timestamptz := TIMESTAMPTZ '2026-12-14 09:00:00+00';
    url text := 'https://www.sec.gov/Archives/edgar/daily-index/2026/QTR4/master.20261211.idx';
    proof jsonb;
    decoded jsonb;
    projected jsonb;
    replay jsonb;
    rejected boolean := false;
BEGIN
    proof := investment_os_internal.br_bronze_sec_response_proof_v1(
        d,1,101,url,dispatched,dispatched+interval '1 minute',101,
        dispatched+interval '2 seconds',200,false,false,body);
    IF proof->>'status' IS DISTINCT FROM 'RESPONSE_READY'
        OR proof->>'response_hash_basis' IS DISTINCT FROM 'DECODED_HTTP_TEXT_UTF8'
        OR proof->>'response_sha256' IS DISTINCT FROM encode(sha256(convert_to(body,'UTF8')),'hex')
        OR (proof->>'response_bytes')::int IS DISTINCT FROM octet_length(convert_to(body,'UTF8')) THEN
        RAISE EXCEPTION 'Response identity mismatch';
    END IF;
    decoded := investment_os_internal.br_bronze_sec_decode_daily_index_v1(convert_to(body,'UTF8'),d);
    projected := investment_os_internal.br_silver_sec_daily_index_project_v1(
        decoded,d,ARRAY['0000000001','0000000002']);
    IF projected->>'source_rows' IS DISTINCT FROM '3'
        OR projected->>'parsed_rows' IS DISTINCT FROM '3'
        OR projected->>'all_scope_rows' IS DISTINCT FROM '2'
        OR jsonb_array_length(projected->'candidates') IS DISTINCT FROM 2
        OR projected#>>'{candidates,1,form}' IS DISTINCT FROM '10-K/A'
        OR projected#>>'{candidates,0,accession}' IS DISTINCT FROM projected#>>'{candidates,1,accession}' THEN
        RAISE EXCEPTION 'Projection mismatch';
    END IF;
    PERFORM set_config('TimeZone','America/Los_Angeles',true);
    PERFORM set_config('DateStyle','SQL, DMY',true);
    replay := investment_os_internal.br_bronze_sec_response_proof_v1(
        d,1,101,url,dispatched,dispatched+interval '1 minute',101,
        dispatched+interval '2 seconds',200,false,false,body);
    IF replay IS DISTINCT FROM proof OR projected IS DISTINCT FROM
        investment_os_internal.br_silver_sec_daily_index_project_v1(
            investment_os_internal.br_bronze_sec_decode_daily_index_v1(convert_to(body,'UTF8'),d),
            d,ARRAY['0000000002','0000000001']) THEN
        RAISE EXCEPTION 'Composite replay mismatch';
    END IF;
    replay := investment_os_internal.br_bronze_sec_response_proof_v1(
        d,1,101,url,dispatched,dispatched+interval '1 minute',101,
        dispatched+interval '2 seconds',200,false,false,body||'broken tail');
    IF replay->>'status' IS DISTINCT FROM 'RESPONSE_READY'
        OR replay->>'response_sha256' IS NOT DISTINCT FROM proof->>'response_sha256' THEN
        RAISE EXCEPTION 'Transport proof incorrectly conflates content';
    END IF;
    BEGIN
        PERFORM investment_os_internal.br_bronze_sec_decode_daily_index_v1(
            convert_to(body||'broken tail','UTF8'),d);
    EXCEPTION WHEN OTHERS THEN rejected := true;
    END;
    IF NOT rejected THEN RAISE EXCEPTION 'Malformed tail accepted'; END IF;
    rejected := false;
    BEGIN
        PERFORM investment_os_internal.br_silver_sec_daily_index_project_v1(
            investment_os_internal.br_bronze_sec_decode_daily_index_v1(
                convert_to(replace(body,'20261211|edgar/data/2','20261210|edgar/data/2'),'UTF8'),d),
            d,ARRAY['0000000001','0000000002']);
    EXCEPTION WHEN OTHERS THEN rejected := true;
    END;
    IF NOT rejected THEN RAISE EXCEPTION 'Late-date policy bypassed'; END IF;
END
$test$;
