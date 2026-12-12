-- Actual application DDL has already been installed by exact ledger bytes.
-- First verify no runtime grant was introduced; grant only a synthetic test role.
DO $precheck$
BEGIN
    IF NOT (SELECT relrowsecurity FROM pg_class
        WHERE oid = 'investment_os_internal.br_bronze_capture_v1'::regclass)
       OR has_table_privilege('anon', 'investment_os_internal.br_bronze_capture_v1', 'SELECT')
       OR has_any_column_privilege('authenticated', 'investment_os_internal.br_bronze_capture_v1', 'INSERT')
       OR has_any_column_privilege('service_role', 'investment_os_internal.br_bronze_capture_v1', 'INSERT')
       OR has_table_privilege('service_role', 'investment_os_internal.br_bronze_capture_v1', 'SELECT')
    THEN RAISE EXCEPTION 'SCHEMA_ACTIVATED_OR_PUBLIC'; END IF;
END;
$precheck$;
CREATE ROLE bronze_schema_fixture_writer NOLOGIN;
GRANT USAGE ON SCHEMA investment_os_internal TO bronze_schema_fixture_writer;
GRANT SELECT ON investment_os_internal.br_bronze_capture_v1 TO bronze_schema_fixture_writer;
GRANT INSERT (source_profile, source_url, retrieved_at, media_type, parser_version, body)
    ON investment_os_internal.br_bronze_capture_v1 TO bronze_schema_fixture_writer;
CREATE POLICY capture_read ON investment_os_internal.br_bronze_capture_v1
    FOR SELECT TO bronze_schema_fixture_writer USING (true);
CREATE POLICY capture_append ON investment_os_internal.br_bronze_capture_v1
    FOR INSERT TO bronze_schema_fixture_writer WITH CHECK (true);

-- Synthetic bytes, deliberately not a source payload. Actual SQL constraints, RLS and replay.
SET ROLE bronze_schema_fixture_writer;
DO $test$
DECLARE
    body bytea := convert_to('<synthetic/>', 'UTF8');
    url text := 'https://home.treasury.gov/sites/default/files/interest-rates/yield.xml';
    first_id uuid;
    repeated_id uuid;
    actual_hash text;
    first_retrieved timestamptz := TIMESTAMPTZ '2024-02-02 12:00+00';
    original_retrieved timestamptz;
    row_total integer;
    scenario record;
    failure boolean;
BEGIN
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile, source_url, retrieved_at, media_type, parser_version, body)
    VALUES ('US_TREASURY_STATIC', url, first_retrieved, 'application/xml', '1.0.0', body)
    RETURNING capture_id, body_sha256 INTO first_id, actual_hash;
    IF first_id IS NULL OR actual_hash IS DISTINCT FROM encode(sha256(body), 'hex') THEN
        RAISE EXCEPTION 'CAPTURE_HASH_OR_ID';
    END IF;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile, source_url, retrieved_at, media_type, parser_version, body)
    VALUES ('US_TREASURY_STATIC', url, first_retrieved + interval '1 day', 'application/xml', '1.0.0', body)
    ON CONFLICT (source_profile, body_sha256) DO NOTHING;
    SELECT c.capture_id, c.retrieved_at INTO repeated_id, original_retrieved
    FROM investment_os_internal.br_bronze_capture_v1 c
    WHERE c.source_profile = 'US_TREASURY_STATIC' AND c.body_sha256 = actual_hash;
    IF repeated_id IS DISTINCT FROM first_id OR original_retrieved IS DISTINCT FROM first_retrieved THEN
        RAISE EXCEPTION 'CAPTURE_REPLAY';
    END IF;

    FOR scenario IN SELECT * FROM (VALUES
        ('UNAPPROVED', url, first_retrieved, 'application/xml', '1.0.0', body),
        ('US_TREASURY_STATIC', url || '?extra=1', first_retrieved, 'application/xml', '1.0.0', body),
        ('US_TREASURY_STATIC', url, first_retrieved, 'text/html', '1.0.0', body),
        ('US_TREASURY_STATIC', url, first_retrieved, 'application/xml', '2.0.0', body),
        ('US_TREASURY_STATIC', url, first_retrieved, 'application/xml', '1.0.0', ''::bytea),
        ('US_TREASURY_STATIC', url, first_retrieved, 'application/xml', '1.0.0',
            convert_to(repeat('x', 65537), 'UTF8')),
        ('US_TREASURY_STATIC', url, TIMESTAMPTZ '2099-01-01 00:00+00', 'application/xml', '1.0.0', body)
    ) AS cases(profile, endpoint, retrieved, media, version, bytes)
    LOOP
        failure := false;
        BEGIN
            INSERT INTO investment_os_internal.br_bronze_capture_v1
                (source_profile, source_url, retrieved_at, media_type, parser_version, body)
            VALUES (scenario.profile, scenario.endpoint, scenario.retrieved, scenario.media,
                scenario.version, scenario.bytes);
        EXCEPTION WHEN check_violation THEN failure := true;
        END;
        IF NOT failure THEN RAISE EXCEPTION 'CAPTURE_REJECT_FAILED'; END IF;
    END LOOP;

    BEGIN
        INSERT INTO investment_os_internal.br_bronze_capture_v1
            (source_profile, source_url, retrieved_at, media_type, parser_version, body)
        VALUES ('US_TREASURY_STATIC', url, first_retrieved, 'application/xml', '1.0.0',
            convert_to('<synthetic-revision/>', 'UTF8'));
        IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1) <> 2 THEN
            RAISE EXCEPTION 'CAPTURE_REVISION';
        END IF;
        RAISE EXCEPTION USING ERRCODE = 'Z9004', MESSAGE = 'EXPECTED_ROLLBACK';
    EXCEPTION WHEN SQLSTATE 'Z9004' THEN NULL;
    END;
    SELECT count(*) INTO row_total FROM investment_os_internal.br_bronze_capture_v1;
    IF row_total <> 1 THEN RAISE EXCEPTION 'CAPTURE_ROLLBACK'; END IF;
    IF has_table_privilege(current_user, 'investment_os_internal.br_bronze_capture_v1', 'UPDATE')
       OR has_table_privilege(current_user, 'investment_os_internal.br_bronze_capture_v1', 'DELETE')
       OR has_column_privilege(current_user, 'investment_os_internal.br_bronze_capture_v1', 'recorded_at', 'INSERT')
       OR has_column_privilege(current_user, 'investment_os_internal.br_bronze_capture_v1', 'body_sha256', 'INSERT')
    THEN RAISE EXCEPTION 'CAPTURE_WRITER_ACL'; END IF;
END;
$test$;
RESET ROLE;

DO $acl$
DECLARE
    client text;
BEGIN
    FOR client IN SELECT unnest(ARRAY['anon', 'authenticated', 'service_role']) LOOP
        IF has_table_privilege(client, 'investment_os_internal.br_bronze_capture_v1', 'SELECT')
           OR has_any_column_privilege(client, 'investment_os_internal.br_bronze_capture_v1', 'INSERT')
        THEN RAISE EXCEPTION 'CAPTURE_CLIENT_ACL'; END IF;
    END LOOP;
END;
$acl$;
