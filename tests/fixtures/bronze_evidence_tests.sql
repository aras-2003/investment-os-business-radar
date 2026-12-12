-- Synthetic bytes, deliberately not a source payload. Actual SQL constraints, RLS and replay.
SET ROLE bronze_fixture_writer;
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
    INSERT INTO bronze_evidence_fixture.capture
        (source_profile, source_url, retrieved_at, media_type, parser_version, body)
    VALUES ('US_TREASURY_STATIC', url, first_retrieved, 'application/xml', '1.0.0', body)
    RETURNING capture_id, body_sha256 INTO first_id, actual_hash;
    IF first_id IS NULL OR actual_hash IS DISTINCT FROM encode(sha256(body), 'hex') THEN
        RAISE EXCEPTION 'CAPTURE_HASH_OR_ID';
    END IF;
    INSERT INTO bronze_evidence_fixture.capture
        (source_profile, source_url, retrieved_at, media_type, parser_version, body)
    VALUES ('US_TREASURY_STATIC', url, first_retrieved + interval '1 day', 'application/xml', '1.0.0', body)
    ON CONFLICT (source_profile, body_sha256) DO NOTHING;
    SELECT c.capture_id, c.retrieved_at INTO repeated_id, original_retrieved
    FROM bronze_evidence_fixture.capture c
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
            INSERT INTO bronze_evidence_fixture.capture
                (source_profile, source_url, retrieved_at, media_type, parser_version, body)
            VALUES (scenario.profile, scenario.endpoint, scenario.retrieved, scenario.media,
                scenario.version, scenario.bytes);
        EXCEPTION WHEN check_violation THEN failure := true;
        END;
        IF NOT failure THEN RAISE EXCEPTION 'CAPTURE_REJECT_FAILED'; END IF;
    END LOOP;

    BEGIN
        INSERT INTO bronze_evidence_fixture.capture
            (source_profile, source_url, retrieved_at, media_type, parser_version, body)
        VALUES ('US_TREASURY_STATIC', url, first_retrieved, 'application/xml', '1.0.0',
            convert_to('<synthetic-revision/>', 'UTF8'));
        IF (SELECT count(*) FROM bronze_evidence_fixture.capture) <> 2 THEN
            RAISE EXCEPTION 'CAPTURE_REVISION';
        END IF;
        RAISE EXCEPTION USING ERRCODE = 'Z9004', MESSAGE = 'EXPECTED_ROLLBACK';
    EXCEPTION WHEN SQLSTATE 'Z9004' THEN NULL;
    END;
    SELECT count(*) INTO row_total FROM bronze_evidence_fixture.capture;
    IF row_total <> 1 THEN RAISE EXCEPTION 'CAPTURE_ROLLBACK'; END IF;
    IF has_table_privilege(current_user, 'bronze_evidence_fixture.capture', 'UPDATE')
       OR has_table_privilege(current_user, 'bronze_evidence_fixture.capture', 'DELETE')
       OR has_column_privilege(current_user, 'bronze_evidence_fixture.capture', 'recorded_at', 'INSERT')
       OR has_column_privilege(current_user, 'bronze_evidence_fixture.capture', 'body_sha256', 'INSERT')
    THEN RAISE EXCEPTION 'CAPTURE_WRITER_ACL'; END IF;
END;
$test$;
RESET ROLE;

DO $acl$
DECLARE
    client text;
BEGIN
    FOR client IN SELECT unnest(ARRAY['anon', 'authenticated', 'service_role']) LOOP
        IF has_schema_privilege(client, 'bronze_evidence_fixture', 'USAGE')
           OR has_table_privilege(client, 'bronze_evidence_fixture.capture', 'SELECT')
           OR has_any_column_privilege(client, 'bronze_evidence_fixture.capture', 'INSERT')
        THEN RAISE EXCEPTION 'CAPTURE_CLIENT_ACL'; END IF;
    END LOOP;
END;
$acl$;
