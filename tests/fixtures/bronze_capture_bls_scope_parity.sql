-- Synthetic data only. Install after shared v1 and v2 migration/fixtures.
DO $test$
<<probe>>
DECLARE
    body bytea := convert_to('{"synthetic":true}', 'UTF8');
    url text := 'https://api.bls.gov/publicAPI/v1/timeseries/data/';
    retrieved timestamptz := TIMESTAMPTZ '2024-01-18 15:00:00+00';
    first_id uuid;
    repeated_id uuid;
    before_rows bigint;
    scenario record;
    rejected boolean;
BEGIN
    IF NOT (SELECT relrowsecurity FROM pg_class
        WHERE oid = 'investment_os_internal.br_bronze_capture_v1'::regclass)
       OR EXISTS (
           SELECT 1 FROM pg_roles WHERE rolname IN ('anon', 'authenticated', 'service_role')
             AND (has_table_privilege(oid, 'investment_os_internal.br_bronze_capture_v1',
                    'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                  OR has_any_column_privilege(oid, 'investment_os_internal.br_bronze_capture_v1',
                    'SELECT,INSERT,UPDATE,REFERENCES'))
       )
    THEN RAISE EXCEPTION 'BLS_BRONZE_ACL'; END IF;
    IF NOT EXISTS (SELECT 1 FROM investment_os_internal.br_bronze_capture_v1
        WHERE source_profile = 'US_TREASURY_STATIC')
       OR NOT EXISTS (SELECT 1 FROM investment_os_internal.br_bronze_capture_v1
        WHERE source_profile = 'DOL_CLAIMS_PDF')
    THEN RAISE EXCEPTION 'BLS_PRIOR_PROFILES_MISSING'; END IF;
    SELECT count(*) INTO before_rows FROM investment_os_internal.br_bronze_capture_v1;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile, source_url, retrieved_at, media_type, parser_version, body)
    VALUES ('BLS_EMP_HISTORY_V1', url, retrieved, 'application/json', '1.0.0', body)
    RETURNING capture_id INTO first_id;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile, source_url, retrieved_at, media_type, parser_version, body)
    VALUES ('BLS_EMP_HISTORY_V1', url, retrieved + interval '1 day', 'application/json', '1.0.0', body)
    ON CONFLICT (source_profile, body_sha256) DO NOTHING;
    SELECT capture_id INTO STRICT repeated_id FROM investment_os_internal.br_bronze_capture_v1
    WHERE source_profile = 'BLS_EMP_HISTORY_V1'
      AND body_sha256 = encode(sha256(probe.body), 'hex') AND retrieved_at = retrieved;
    IF repeated_id IS DISTINCT FROM first_id THEN RAISE EXCEPTION 'BLS_BRONZE_REPLAY'; END IF;
    FOR scenario IN SELECT * FROM (VALUES
        ('BLS_EMP_HISTORY_V1', url || '?extra=1', 'application/json', '1.0.0', body),
        ('BLS_EMP_HISTORY_V1', replace(url, 'api.bls.gov', 'example.com'), 'application/json', '1.0.0', body),
        ('BLS_EMP_HISTORY_V1', url, 'text/html', '1.0.0', body),
        ('BLS_EMP_HISTORY_V1', url, 'application/json', '2.0.0', body),
        ('BLS_EMP_HISTORY_V1', url, 'application/json', '1.0.0', ''::bytea),
        ('BLS_EMP_HISTORY_V1', url, 'application/json', '1.0.0', convert_to(repeat('x', 262145), 'UTF8')),
        ('UNAPPROVED', url, 'application/json', '1.0.0', body)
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
        IF NOT rejected THEN RAISE EXCEPTION 'BLS_BRONZE_SCOPE_REJECT'; END IF;
    END LOOP;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1) <> before_rows + 1 THEN
        RAISE EXCEPTION 'BLS_BRONZE_PARTIAL_WRITE';
    END IF;
END;
$test$;
