-- Synthetic BLS history capture. Run only after exact v1/v2/v3 migrations.
DO $test$
DECLARE
    payload bytea := convert_to('{"status":"REQUEST_SUCCEEDED","synthetic":true}', 'UTF8');
    endpoint text := 'https://api.bls.gov/publicAPI/v1/timeseries/data/';
    profile text := 'BLS_LATEST_VINTAGE_RESEARCH_ONLY';
    captured timestamptz := TIMESTAMPTZ '2026-12-12 17:00:00+00';
    first_id uuid;
    repeated_id uuid;
    total bigint;
    scenario record;
    rejected boolean;
BEGIN
    IF NOT (SELECT relrowsecurity FROM pg_class
        WHERE oid = 'investment_os_internal.br_bronze_capture_v1'::regclass)
       OR has_table_privilege('anon', 'investment_os_internal.br_bronze_capture_v1', 'SELECT')
       OR has_any_column_privilege('authenticated', 'investment_os_internal.br_bronze_capture_v1', 'INSERT')
       OR has_any_column_privilege('service_role', 'investment_os_internal.br_bronze_capture_v1', 'INSERT')
       OR has_table_privilege('service_role', 'investment_os_internal.br_bronze_capture_v1', 'SELECT') THEN
        RAISE EXCEPTION 'BLS_BRONZE_ACL';
    END IF;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile, source_url, retrieved_at, media_type, parser_version, body)
    VALUES (profile, endpoint, captured, 'application/json', '1.0.0', payload)
    RETURNING capture_id INTO first_id;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile, source_url, retrieved_at, media_type, parser_version, body)
    VALUES (profile, endpoint, captured, 'application/json', '1.0.0', payload)
    ON CONFLICT (source_profile, body_sha256) DO NOTHING;
    SELECT capture_id INTO STRICT repeated_id FROM investment_os_internal.br_bronze_capture_v1
    WHERE source_profile = profile AND body_sha256 = encode(sha256(payload), 'hex');
    IF first_id IS DISTINCT FROM repeated_id THEN RAISE EXCEPTION 'BLS_BRONZE_REPLAY'; END IF;
    SELECT count(*) INTO total FROM investment_os_internal.br_bronze_capture_v1;
    FOR scenario IN SELECT * FROM (VALUES
        (profile, endpoint || '?extra=1', 'application/json', '1.0.0', payload),
        (profile, replace(endpoint, 'api.bls.gov', 'example.com'), 'application/json', '1.0.0', payload),
        (profile, endpoint, 'text/html', '1.0.0', payload),
        (profile, endpoint, 'application/json', '2.0.0', payload),
        (profile, endpoint, 'application/json', '1.0.0', decode('', 'hex')),
        (profile, endpoint, 'application/json', '1.0.0', convert_to(repeat('x', 262145), 'UTF8')),
        ('BLS_UNAPPROVED', endpoint, 'application/json', '1.0.0', payload)
    ) AS cases(source, url, media, version, bytes)
    LOOP
        rejected := false;
        BEGIN
            INSERT INTO investment_os_internal.br_bronze_capture_v1
                (source_profile, source_url, retrieved_at, media_type, parser_version, body)
            VALUES (scenario.source, scenario.url, captured, scenario.media, scenario.version, scenario.bytes);
        EXCEPTION WHEN check_violation THEN rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'BLS_BRONZE_SCOPE_REJECT'; END IF;
    END LOOP;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1) <> total THEN
        RAISE EXCEPTION 'BLS_BRONZE_PARTIAL_WRITE';
    END IF;
END;
$test$;
