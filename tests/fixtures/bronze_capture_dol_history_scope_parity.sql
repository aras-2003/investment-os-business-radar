-- Synthetic regression only; positive history bytes are verified privately.
DO $test$
DECLARE
    t timestamptz:=clock_timestamp()-interval '1 minute';
    c record;
    cid uuid;
    ids uuid[]:='{}';
    prior bigint;
BEGIN
    SELECT count(*) INTO prior FROM investment_os_internal.br_bronze_capture_v1;
    FOR c IN SELECT * FROM (VALUES
        ('DOL_CLAIMS_PDF','https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20261210.pdf',
            'application/pdf','%PDF-synthetic v7'),
        ('ETFIQ_COMPUTED_PAGE_V1','https://etfiq.com/markets/sectors/',
            'application/vnd.br.etfiq-computed+json','{"synthetic":"v7"}')
    ) x(profile,url,media,payload) LOOP
        INSERT INTO investment_os_internal.br_bronze_capture_v1(
            source_profile,source_url,retrieved_at,media_type,parser_version,body)
        VALUES(c.profile,c.url,t,c.media,'1.0.0',convert_to(c.payload,'UTF8'))
        RETURNING capture_id INTO cid;
        ids:=array_append(ids,cid);
    END LOOP;
    FOR c IN SELECT * FROM (VALUES
        ('https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20251562.pdf',472088),
        ('https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20261749.pdf',538195),
        ('https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20251563.pdf',472088)
    ) x(url,bytes) LOOP
        BEGIN
            INSERT INTO investment_os_internal.br_bronze_capture_v1(
                source_profile,source_url,retrieved_at,media_type,parser_version,body)
            VALUES('DOL_CLAIMS_HISTORY_PDF_V1',c.url,t,'application/pdf','1.0.0',
                convert_to('%PDF-'||repeat('x',c.bytes-5),'UTF8'));
            RAISE EXCEPTION 'DOL_HISTORY_SCOPE_ACCEPTED_FORGERY';
        EXCEPTION WHEN check_violation THEN NULL;
        END;
    END LOOP;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>prior+2
        OR NOT (SELECT relrowsecurity FROM pg_class
            WHERE oid='investment_os_internal.br_bronze_capture_v1'::regclass)
    THEN RAISE EXCEPTION 'DOL_HISTORY_SCOPE_REGRESSION'; END IF;
    DELETE FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=ANY(ids);
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>prior
    THEN RAISE EXCEPTION 'DOL_HISTORY_SCOPE_CLEANUP'; END IF;
END;
$test$;
