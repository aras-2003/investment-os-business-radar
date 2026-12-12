-- Synthetic data only. Execute after v1 schema and v2 source-scope migration.
DO $test$
DECLARE
    pdf bytea := convert_to('%PDF-1.7 synthetic test body', 'UTF8');
    pdf_url text := 'https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20240001.pdf';
    xml_url text := 'https://home.treasury.gov/sites/default/files/interest-rates/yield.xml';
    retrieved timestamptz := TIMESTAMPTZ '2024-01-18 15:00:00+00';
    first_id uuid;
    repeated_id uuid;
    row_total bigint;
    scenario record;
    rejected boolean;
BEGIN
    IF NOT (SELECT relrowsecurity FROM pg_class
        WHERE oid = 'investment_os_internal.br_bronze_capture_v1'::regclass)
       OR has_table_privilege('anon', 'investment_os_internal.br_bronze_capture_v1', 'SELECT')
       OR has_any_column_privilege('authenticated', 'investment_os_internal.br_bronze_capture_v1', 'INSERT')
       OR has_any_column_privilege('service_role', 'investment_os_internal.br_bronze_capture_v1', 'INSERT')
       OR has_table_privilege('service_role', 'investment_os_internal.br_bronze_capture_v1', 'SELECT') THEN
        RAISE EXCEPTION 'DOL_BRONZE_ACL';
    END IF;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile, source_url, retrieved_at, media_type, parser_version, body)
    VALUES ('DOL_CLAIMS_PDF', pdf_url, retrieved, 'application/pdf', '1.0.0', pdf)
    RETURNING capture_id INTO first_id;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile, source_url, retrieved_at, media_type, parser_version, body)
    VALUES ('DOL_CLAIMS_PDF', pdf_url, retrieved + interval '1 day', 'application/pdf', '1.0.0', pdf)
    ON CONFLICT (source_profile, body_sha256) DO NOTHING;
    SELECT capture_id INTO STRICT repeated_id FROM investment_os_internal.br_bronze_capture_v1
    WHERE source_profile = 'DOL_CLAIMS_PDF' AND body_sha256 = encode(sha256(pdf), 'hex');
    IF first_id IS DISTINCT FROM repeated_id THEN RAISE EXCEPTION 'DOL_BRONZE_REPLAY'; END IF;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile, source_url, retrieved_at, media_type, parser_version, body)
    VALUES ('US_TREASURY_STATIC', xml_url, retrieved, 'application/xml', '1.0.0',
        convert_to('<scope-v2-synthetic/>', 'UTF8'));
    SELECT count(*) INTO row_total FROM investment_os_internal.br_bronze_capture_v1;
    FOR scenario IN SELECT * FROM (VALUES
        ('DOL_CLAIMS_PDF', pdf_url || '?extra=1', 'application/pdf', '1.0.0', pdf),
        ('DOL_CLAIMS_PDF', replace(pdf_url, 'www.dol.gov', 'example.com'),
            'application/pdf', '1.0.0', pdf),
        ('DOL_CLAIMS_PDF', 'https://oui.doleta.gov/press/2024/011824.pdf', 'application/pdf', '1.0.0', pdf),
        ('DOL_CLAIMS_PDF', pdf_url, 'application/xml', '1.0.0', pdf),
        ('DOL_CLAIMS_PDF', pdf_url, 'application/pdf', '2.0.0', pdf),
        ('DOL_CLAIMS_PDF', pdf_url, 'application/pdf', '1.0.0', convert_to('<html/>', 'UTF8')),
        ('DOL_CLAIMS_PDF', pdf_url, 'application/pdf', '1.0.0',
            convert_to('%PDF-' || repeat('x', 1048572), 'UTF8')),
        ('US_TREASURY_STATIC', xml_url, 'application/xml', '1.0.0',
            convert_to(repeat('x', 65537), 'UTF8')),
        ('UNAPPROVED', pdf_url, 'application/pdf', '1.0.0', pdf)
    ) AS cases(profile, endpoint, media, version, bytes)
    LOOP
        rejected := false;
        BEGIN
            INSERT INTO investment_os_internal.br_bronze_capture_v1
                (source_profile, source_url, retrieved_at, media_type, parser_version, body)
            VALUES (scenario.profile, scenario.endpoint, retrieved, scenario.media,
                scenario.version, scenario.bytes);
        EXCEPTION WHEN check_violation THEN rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'DOL_BRONZE_SCOPE_REJECT'; END IF;
    END LOOP;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1) <> row_total THEN
        RAISE EXCEPTION 'DOL_BRONZE_PARTIAL_WRITE';
    END IF;
END;
$test$;
