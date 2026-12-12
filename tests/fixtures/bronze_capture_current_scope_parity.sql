-- Bounded cumulative scope. Synthetic values only; not a provider request.
DO $test$
<<probe>>
DECLARE
    before_rows bigint;
    prior_hash text;
    after_hash text;
    ts timestamptz := statement_timestamp()-interval '1 minute';
    bls_url text := 'https://api.bls.gov/publicAPI/v1/timeseries/data/';
    nbp_url text := 'https://api.nbp.pl/api/exchangerates/tables/a/2026-12-11/2026-12-11/?format=json';
    html_url text := 'https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/';
    c record;
    n int := 0;
    rejected boolean;
    first_id uuid;
    repeated_id uuid;
BEGIN
    SELECT count(*),encode(sha256(convert_to(coalesce(jsonb_agg(
        jsonb_build_array(capture_id,body_sha256,retrieved_at,recorded_at)
        ORDER BY capture_id)::text,'[]'),'UTF8')),'hex')
    INTO before_rows,prior_hash FROM investment_os_internal.br_bronze_capture_v1;
    IF NOT (SELECT relrowsecurity FROM pg_class
        WHERE oid='investment_os_internal.br_bronze_capture_v1'::regclass)
       OR EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
          AND (has_table_privilege(oid,'investment_os_internal.br_bronze_capture_v1',
              'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
            OR has_any_column_privilege(oid,'investment_os_internal.br_bronze_capture_v1',
              'SELECT,INSERT,UPDATE,REFERENCES')))
       THEN RAISE EXCEPTION 'SCOPE_V5_ACL'; END IF;
    FOR c IN SELECT * FROM (VALUES
        ('BLS_EMP_CURRENT_V1',bls_url,'application/json',100),
        ('NBP_FX_DAILY_API_V1',nbp_url,'application/json',101),
        ('NBP_FX_DAILY_HTML_V1',html_url,'text/html',102)
    ) x(profile,url,media,bytes) LOOP
        INSERT INTO investment_os_internal.br_bronze_capture_v1
            (source_profile,source_url,retrieved_at,media_type,parser_version,body)
        VALUES(c.profile,c.url,ts,c.media,'1.0.0',convert_to(repeat('x',c.bytes),'UTF8'))
        RETURNING capture_id INTO first_id;
        INSERT INTO investment_os_internal.br_bronze_capture_v1
            (source_profile,source_url,retrieved_at,media_type,parser_version,body)
        VALUES(c.profile,c.url,ts+interval '1 second',c.media,'1.0.0',convert_to(repeat('x',c.bytes),'UTF8'))
        ON CONFLICT (source_profile,body_sha256) DO NOTHING;
        SELECT capture_id INTO STRICT repeated_id FROM investment_os_internal.br_bronze_capture_v1
        WHERE source_profile=c.profile AND retrieved_at=ts
          AND body_sha256=encode(sha256(convert_to(repeat('x',c.bytes),'UTF8')),'hex');
        IF first_id IS DISTINCT FROM repeated_id THEN RAISE EXCEPTION 'SCOPE_V5_REPLAY'; END IF;
    END LOOP;
    FOR c IN SELECT * FROM (VALUES
        ('BLS_EMP_CURRENT_V1',bls_url,'application/json','1.0.0',99),
        ('BLS_EMP_CURRENT_V1',bls_url,'application/json','1.0.0',200001),
        ('BLS_EMP_CURRENT_V1',bls_url||'x','application/json','1.0.0',100),
        ('BLS_EMP_CURRENT_V1',bls_url,'text/html','1.0.0',100),
        ('BLS_EMP_CURRENT_V1',bls_url,'application/json','2.0.0',100),
        ('NBP_FX_DAILY_API_V1',replace(nbp_url,'11/2026-12-11','10/2026-12-11'),
            'application/json','1.0.0',100),
        ('NBP_FX_DAILY_API_V1',nbp_url||'&x=1','application/json','1.0.0',100),
        ('NBP_FX_DAILY_API_V1',nbp_url,'application/json','1.0.0',65537),
        ('NBP_FX_DAILY_HTML_V1',html_url,'application/json','1.0.0',100),
        ('NBP_FX_DAILY_HTML_V1',html_url,'text/html','1.0.0',524289),
        ('NBP_FX_DAILY_HTML_V1',html_url||'x','text/html','1.0.0',100),
        ('UNAPPROVED',bls_url,'application/json','1.0.0',100)
    ) x(profile,url,media,version,bytes) LOOP
        rejected := false;
        BEGIN
            INSERT INTO investment_os_internal.br_bronze_capture_v1
                (source_profile,source_url,retrieved_at,media_type,parser_version,body)
            VALUES(c.profile,c.url,ts,c.media,c.version,convert_to(repeat('y',c.bytes),'UTF8'));
        EXCEPTION WHEN check_violation THEN rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'SCOPE_V5_NEGATIVE_ACCEPTED'; END IF;
        n := n+1;
    END LOOP;
    SELECT encode(sha256(convert_to(coalesce(jsonb_agg(
        jsonb_build_array(capture_id,body_sha256,retrieved_at,recorded_at)
        ORDER BY capture_id)::text,'[]'),'UTF8')),'hex') INTO after_hash
    FROM investment_os_internal.br_bronze_capture_v1
    WHERE source_profile NOT IN ('BLS_EMP_CURRENT_V1','NBP_FX_DAILY_API_V1','NBP_FX_DAILY_HTML_V1');
    IF n<>12 OR prior_hash IS DISTINCT FROM after_hash
       OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>before_rows+3
       THEN RAISE EXCEPTION 'SCOPE_V5_PRESERVATION'; END IF;
    RAISE NOTICE 'PASS: cumulative v5, three new profiles, twelve rejections, replay, prior evidence and ACL';
END;
$test$;
