-- Synthetic only; execute after retained_payload_matches_v1.sql in isolated TEST.
DO $test$
DECLARE
    body text := '[{"date":"2026-01-05","open":10,"high":12,"low":9,"close":11,"adjusted_close":10,"volume":100}]';
    bad text;
    dates date[] := ARRAY['2026-01-05'::date];
    raw_hash text := encode(sha256(convert_to('[{"date": "2026-01-05", "value": 11}]','UTF8')),'hex');
    adj_hash text := encode(sha256(convert_to('[{"date": "2026-01-05", "value": 10}]','UTF8')),'hex');
    digest text;
BEGIN
    digest := encode(sha256(convert_to(body,'UTF8')),'hex');
    IF NOT investment_os_internal.br_silver_eodhd_retained_payload_matches_v1(body,digest,dates,raw_hash,adj_hash) THEN
        RAISE EXCEPTION 'positive case rejected';
    END IF;
    bad := replace(body,'"high":12','"high":8');
    IF investment_os_internal.br_silver_eodhd_retained_payload_matches_v1(
        bad,encode(sha256(convert_to(bad,'UTF8')),'hex'),dates,raw_hash,adj_hash) THEN
        RAISE EXCEPTION 'invalid OHLC accepted';
    END IF;
    bad := replace(body,'"volume":100','"volume":-1');
    IF investment_os_internal.br_silver_eodhd_retained_payload_matches_v1(
        bad,encode(sha256(convert_to(bad,'UTF8')),'hex'),dates,raw_hash,adj_hash) THEN
        RAISE EXCEPTION 'negative volume accepted';
    END IF;
    IF investment_os_internal.br_silver_eodhd_retained_payload_matches_v1(body||' ',digest,dates,raw_hash,adj_hash)
        OR investment_os_internal.br_silver_eodhd_retained_payload_matches_v1(body,digest,dates,adj_hash,raw_hash)
        OR investment_os_internal.br_silver_eodhd_retained_payload_matches_v1(
            body,digest,ARRAY['2026-01-06'::date],raw_hash,adj_hash)
        OR investment_os_internal.br_silver_eodhd_retained_payload_matches_v1(
            body,digest,ARRAY[dates[1],dates[1]],raw_hash,adj_hash) THEN
        RAISE EXCEPTION 'hash or calendar mismatch accepted';
    END IF;
    IF has_function_privilege('anon',
        'investment_os_internal.br_silver_eodhd_retained_payload_matches_v1(text,text,date[],text,text)','EXECUTE')
        OR has_function_privilege('authenticated',
        'investment_os_internal.br_silver_eodhd_retained_payload_matches_v1(text,text,date[],text,text)','EXECUTE')
        OR has_function_privilege('service_role',
        'investment_os_internal.br_silver_eodhd_retained_payload_matches_v1(text,text,date[],text,text)','EXECUTE') THEN
        RAISE EXCEPTION 'unexpected execute grants';
    END IF;
    FOREACH bad IN ARRAY ARRAY[
        replace(body,'"close":11','"close":"11"'),
        replace(body,'"volume":100','"volume":"100"'),
        replace(body,'"2026-01-05"','"today"'),
        replace(body,'"2026-01-05"','"2026-02-30"'),
        'not json'
    ] LOOP
        IF investment_os_internal.br_silver_eodhd_retained_payload_matches_v1(
            bad,encode(sha256(convert_to(bad,'UTF8')),'hex'),dates,raw_hash,adj_hash)
            IS DISTINCT FROM false THEN RAISE EXCEPTION 'invalid source body accepted'; END IF;
    END LOOP;
    PERFORM set_config('DateStyle','SQL, DMY',true);
    IF NOT investment_os_internal.br_silver_eodhd_retained_payload_matches_v1(
        body,digest,dates,raw_hash,adj_hash) THEN RAISE EXCEPTION 'DateStyle drift'; END IF;
END;
$test$;
