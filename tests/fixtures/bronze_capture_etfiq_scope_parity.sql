-- Synthetic scope probes; no provider content, authorization or live HTTP.
DO $test$
DECLARE
    t timestamptz:=clock_timestamp()-interval '1 minute';
    prior jsonb;
    after_rows jsonb;
    c record;
    n int:=0;
    rejected boolean;
    cid uuid;
    repeated_id uuid;
    b bytea;
    added uuid[]:='{}';
    u text:='https://etfiq.com/markets/sectors/';
    media text:='application/vnd.br.etfiq-computed+json';
BEGIN
    SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY capture_id),'[]'::jsonb)
    INTO prior FROM investment_os_internal.br_bronze_capture_v1 x;
    FOR c IN SELECT * FROM (VALUES
        ('US_TREASURY_STATIC','https://home.treasury.gov/sites/default/files/interest-rates/yield.xml',
            'application/xml','synthetic v6 treasury'),
        ('DOL_CLAIMS_PDF','https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20261210.pdf',
            'application/pdf','%PDF-synthetic v6'),
        ('BLS_EMP_HISTORY_V1','https://api.bls.gov/publicAPI/v1/timeseries/data/',
            'application/json','synthetic v6 bls history'),
        ('NBP_FX_HISTORY_API_V1','https://api.nbp.pl/api/exchangerates/tables/a/2024-12-12/2025-03-14/?format=json',
            'application/json','synthetic v6 nbp api'),
        ('NBP_FX_HISTORY_CSV_V1','https://static.nbp.pl/dane/kursy/Archiwum/archiwum_tab_a_2024.csv',
            'text/csv','synthetic v6 nbp csv'),
        ('BLS_EMP_CURRENT_V1','https://api.bls.gov/publicAPI/v1/timeseries/data/',
            'application/json',repeat('v6',50)),
        ('NBP_FX_DAILY_API_V1','https://api.nbp.pl/api/exchangerates/tables/a/2026-12-11/2026-12-11/?format=json',
            'application/json','synthetic v6 daily'),
        ('NBP_FX_DAILY_HTML_V1','https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/',
            'text/html','synthetic v6 html'),
        ('ETFIQ_COMPUTED_PAGE_V1',u,media,'{"synthetic":"sector"}'),
        ('ETFIQ_COMPUTED_PAGE_V1','https://etfiq.com/markets/',media,'{"synthetic":"voo"}'),
        ('ETFIQ_COMPUTED_PAGE_V1','https://etfiq.com/funds/rsp/technical/',media,'{"synthetic":"rsp"}'),
        ('ETFIQ_COMPUTED_PAGE_V1','https://etfiq.com/funds/spy/technical/',media,'{"synthetic":"spy"}')
    ) x(profile,url,media_type,payload) LOOP
        b:=convert_to(c.payload,'UTF8');
        INSERT INTO investment_os_internal.br_bronze_capture_v1(
            source_profile,source_url,retrieved_at,media_type,parser_version,body)
        VALUES(c.profile,c.url,t,c.media_type,'1.0.0',b) RETURNING capture_id INTO cid;
        added:=array_append(added,cid);
        INSERT INTO investment_os_internal.br_bronze_capture_v1(
            source_profile,source_url,retrieved_at,media_type,parser_version,body)
        VALUES(c.profile,c.url,t+interval '1 second',c.media_type,'1.0.0',b)
        ON CONFLICT(source_profile,body_sha256) DO NOTHING;
        SELECT capture_id INTO STRICT repeated_id FROM investment_os_internal.br_bronze_capture_v1
        WHERE source_profile=c.profile AND body_sha256=encode(sha256(b),'hex') AND retrieved_at=t;
        IF cid IS DISTINCT FROM repeated_id THEN RAISE EXCEPTION 'SCOPE_V6_REPLAY'; END IF;
    END LOOP;
    FOR c IN SELECT * FROM (VALUES
        ('ETFIQ_COMPUTED_PAGE_V1',u,media,'1.0.0',0),
        ('ETFIQ_COMPUTED_PAGE_V1',u,media,'1.0.0',65537),
        ('ETFIQ_COMPUTED_PAGE_V1',u||'?x=1',media,'1.0.0',10),
        ('ETFIQ_COMPUTED_PAGE_V1',u,'text/html','1.0.0',10),
        ('ETFIQ_COMPUTED_PAGE_V1',u,'application/json','1.0.0',10),
        ('ETFIQ_COMPUTED_PAGE_V1',u,media,'2.0.0',10),
        ('EODHD_CURRENT_EOD_V1','https://eodhd.com/api/eod/IUIT.LSE','application/json','1.0.0',10)
    ) x(profile,url,media_type,version,bytes) LOOP
        rejected:=false;
        BEGIN
            INSERT INTO investment_os_internal.br_bronze_capture_v1(
                source_profile,source_url,retrieved_at,media_type,parser_version,body)
            VALUES(c.profile,c.url,t,c.media_type,c.version,convert_to(repeat('z',c.bytes),'UTF8'));
        EXCEPTION WHEN check_violation THEN rejected:=true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'SCOPE_V6_NEGATIVE_ACCEPTED'; END IF;
        n:=n+1;
    END LOOP;
    SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY capture_id),'[]'::jsonb)
    INTO after_rows FROM investment_os_internal.br_bronze_capture_v1 x
    WHERE NOT capture_id=ANY(added);
    IF prior IS DISTINCT FROM after_rows OR cardinality(added)<>12 OR n<>7
        OR NOT (SELECT relrowsecurity FROM pg_class
            WHERE oid='investment_os_internal.br_bronze_capture_v1'::regclass)
        OR EXISTS(SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
            AND (has_table_privilege(oid,'investment_os_internal.br_bronze_capture_v1',
                'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                OR has_any_column_privilege(oid,'investment_os_internal.br_bronze_capture_v1',
                    'SELECT,INSERT,UPDATE,REFERENCES')))
    THEN RAISE EXCEPTION 'SCOPE_V6_PRESERVATION'; END IF;
    DELETE FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=ANY(added);
    SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY capture_id),'[]'::jsonb)
    INTO after_rows FROM investment_os_internal.br_bronze_capture_v1 x;
    IF prior IS DISTINCT FROM after_rows THEN RAISE EXCEPTION 'SCOPE_V6_CLEANUP'; END IF;
    RAISE NOTICE 'PASS: eight existing profiles, four computed URLs, seven rejections, replay, ACL and preservation';
END;
$test$;
