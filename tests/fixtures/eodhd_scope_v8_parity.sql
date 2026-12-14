-- Synthetic scope regression; run only in the existing disposable schema CI.
DO $test$
DECLARE
    t timestamptz := clock_timestamp()-interval '1 minute';
    day_at date := (t AT TIME ZONE 'UTC')::date;
    suffix text;
    symbol text;
    item record;
    cid uuid;
    ids uuid[] := '{}';
    prior bigint;
    base_url text := 'https://eodhd.com/api/eod/';
BEGIN
    SELECT count(*) INTO prior FROM investment_os_internal.br_bronze_capture_v1;
    suffix := '?from='||to_char(day_at-365,'YYYY-MM-DD')
        ||'&to='||to_char(day_at-1,'YYYY-MM-DD')||'&period=d&order=a&fmt=json';
    FOREACH symbol IN ARRAY ARRAY['EIMI.LSE','IUIT.LSE','IWDA.LSE','SMH.LSE',
        'WSML.LSE','XDWT.LSE','CLD.WAR','DIG.WAR'] LOOP
        INSERT INTO investment_os_internal.br_bronze_capture_v1(
            source_profile,source_url,retrieved_at,media_type,parser_version,body)
        VALUES('EODHD_CURRENT_EOD_V1',base_url||symbol||suffix,t,'application/json','1.0.0',
            convert_to(jsonb_build_object('synthetic_scope',symbol)::text,'UTF8'))
        RETURNING capture_id INTO cid;
        ids := array_append(ids,cid);
    END LOOP;
    FOR item IN SELECT * FROM (VALUES
        (base_url||'AAPL.US'||suffix,'application/json','1.0.0',1),
        (base_url||'XPL.WAR'||suffix,'application/json','1.0.0',2),
        (base_url||'IUIT.LSE'||replace(suffix,to_char(day_at-365,'YYYY-MM-DD'),
            to_char(day_at-366,'YYYY-MM-DD')),'application/json','1.0.0',3),
        (base_url||'IUIT.LSE'||suffix||'&extra=1','application/json','1.0.0',4),
        (base_url||'IUIT.LSE'||suffix,'text/plain','1.0.0',5),
        (base_url||'IUIT.LSE'||suffix,'application/json','2.0.0',6),
        (base_url||'IUIT.LSE'||suffix,'application/json','1.0.0',0),
        (base_url||'IUIT.LSE'||suffix,'application/json','1.0.0',1048577)
    ) x(url,media,parser,bytes) LOOP
        BEGIN
            INSERT INTO investment_os_internal.br_bronze_capture_v1(
                source_profile,source_url,retrieved_at,media_type,parser_version,body)
            VALUES('EODHD_CURRENT_EOD_V1',item.url,t,item.media,item.parser,
                convert_to(repeat('x',item.bytes),'UTF8'));
            RAISE EXCEPTION 'EODHD_SCOPE_ACCEPTED_INVALID';
        EXCEPTION WHEN check_violation THEN NULL;
        END;
    END LOOP;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>prior+8
        OR NOT (SELECT relrowsecurity FROM pg_class
            WHERE oid='investment_os_internal.br_bronze_capture_v1'::regclass)
        OR EXISTS(SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
            WHERE has_table_privilege(r,'investment_os_internal.br_bronze_capture_v1',
                'SELECT,INSERT,UPDATE,DELETE'))
        OR EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_capture_v1
            WHERE capture_id=ANY(ids) AND body_sha256<>encode(sha256(body),'hex'))
    THEN RAISE EXCEPTION 'EODHD_SCOPE_REGRESSION'; END IF;
    DELETE FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=ANY(ids);
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>prior
    THEN RAISE EXCEPTION 'EODHD_SCOPE_CLEANUP'; END IF;
END;
$test$;
