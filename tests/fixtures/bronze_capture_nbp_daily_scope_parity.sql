-- Disposable database only. Preserve all prior rows, test exactly two new profiles.
DO $test$
DECLARE
    before_rows bigint;
    api_url constant text := 'https://api.nbp.pl/api/exchangerates/tables/a/2024-01-02/2024-01-02/?format=json';
    html_url constant text := 'https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/';
    x record;
    rejected boolean;
BEGIN
    SELECT count(*) INTO before_rows FROM investment_os_internal.br_bronze_capture_v1;
    IF (SELECT count(DISTINCT source_profile) FROM investment_os_internal.br_bronze_capture_v1
        WHERE source_profile IN ('US_TREASURY_STATIC','DOL_CLAIMS_PDF','BLS_EMP_HISTORY_V1',
            'NBP_FX_HISTORY_API_V1','NBP_FX_HISTORY_CSV_V1'))<>5 THEN
        RAISE EXCEPTION 'NBP_DAILY_PRIOR_SCOPE';
    END IF;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile,source_url,retrieved_at,media_type,parser_version,body)
    VALUES ('NBP_FX_DAILY_API_V1',api_url,statement_timestamp(),'application/json','1.0.0',decode('7b7d','hex')),
        ('NBP_FX_DAILY_HTML_V1',html_url,statement_timestamp(),'text/html','1.0.0',convert_to('<html/>','UTF8'));
    FOR x IN SELECT * FROM (VALUES
        ('NBP_FX_DAILY_API_V1',replace(api_url,'/2024-01-02/?','/2024-01-03/?'),'application/json','1.0.0',2),
        ('NBP_FX_DAILY_API_V1',api_url||'&extra=1','application/json','1.0.0',2),
        ('NBP_FX_DAILY_API_V1',api_url,'text/html','1.0.0',2),
        ('NBP_FX_DAILY_API_V1',api_url,'application/json','2.0.0',2),
        ('NBP_FX_DAILY_API_V1',api_url,'application/json','1.0.0',65537),
        ('NBP_FX_DAILY_HTML_V1',html_url||'?extra=1','text/html','1.0.0',2),
        ('NBP_FX_DAILY_HTML_V1',html_url,'text/html','1.0.0',524289)
    ) AS cases(profile,endpoint,media,version,n)
    LOOP
        rejected:=false;
        BEGIN
            INSERT INTO investment_os_internal.br_bronze_capture_v1
                (source_profile,source_url,retrieved_at,media_type,parser_version,body)
            VALUES(x.profile,x.endpoint,statement_timestamp(),x.media,x.version,
                convert_to(repeat('x',x.n),'UTF8'));
        EXCEPTION WHEN check_violation THEN rejected:=true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'NBP_DAILY_SCOPE_REJECT'; END IF;
    END LOOP;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>before_rows+2
       OR NOT (SELECT relrowsecurity FROM pg_class
           WHERE oid='investment_os_internal.br_bronze_capture_v1'::regclass)
       OR EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
           AND (has_table_privilege(oid,'investment_os_internal.br_bronze_capture_v1',
                    'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                OR has_any_column_privilege(oid,'investment_os_internal.br_bronze_capture_v1',
                    'SELECT,INSERT,UPDATE,REFERENCES')))
    THEN RAISE EXCEPTION 'NBP_DAILY_SCOPE_ACL'; END IF;
END
$test$;
