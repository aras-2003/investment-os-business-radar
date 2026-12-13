-- Synthetic FK/constraint probe only; not a qualified historical observation.
DO $test$
DECLARE
    cid uuid;
    day date:=DATE '2026-11-28';
    edition date:=DATE '2026-12-03';
    stamp timestamptz:=(edition+time '08:30') AT TIME ZONE 'America/New_York';
    parser text:='264ab52443435cd90295f759c1c607147af664e3';
BEGIN
    INSERT INTO investment_os_internal.br_bronze_capture_v1(
        source_profile,source_url,retrieved_at,media_type,parser_version,body)
    VALUES('DOL_CLAIMS_PDF','https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20261749.pdf',
        clock_timestamp()-interval '1 minute','application/pdf','1.0.0',
        convert_to('%PDF-synthetic FK only','UTF8')) RETURNING capture_id INTO cid;
    INSERT INTO investment_os_internal.br_dol_history_silver_v1(
        capture_id,observation_date,observed_value,release_date,published_at,parser_commit)
    VALUES(cid,day,200000,edition,stamp,parser);
    BEGIN
        UPDATE investment_os_internal.br_dol_history_silver_v1
        SET canonical_ingest_authorized=true WHERE capture_id=cid;
        RAISE EXCEPTION 'DOL_HISTORY_CANONICAL_FLAG';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    BEGIN
        UPDATE investment_os_internal.br_dol_history_silver_v1
        SET point_in_time_certified=true WHERE capture_id=cid;
        RAISE EXCEPTION 'DOL_HISTORY_PIT_FLAG';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO investment_os_internal.br_dol_history_silver_v1(
            capture_id,observation_date,observed_value,release_date,published_at,parser_commit)
        VALUES(cid,day,200000,edition,stamp,parser);
        RAISE EXCEPTION 'DOL_HISTORY_DUPLICATE';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    BEGIN
        UPDATE investment_os_internal.br_dol_history_silver_v1
        SET capture_id=gen_random_uuid() WHERE capture_id=cid;
        RAISE EXCEPTION 'DOL_HISTORY_ORPHAN';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    IF NOT (SELECT relrowsecurity FROM pg_class
        WHERE oid='investment_os_internal.br_dol_history_silver_v1'::regclass)
        OR EXISTS(SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
            AND (has_table_privilege(oid,'investment_os_internal.br_dol_history_silver_v1',
                'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                OR has_any_column_privilege(oid,'investment_os_internal.br_dol_history_silver_v1',
                    'SELECT,INSERT,UPDATE,REFERENCES')))
        OR (SELECT count(*) FROM investment_os_internal.br_dol_history_silver_v1)<>1
    THEN RAISE EXCEPTION 'DOL_HISTORY_SCHEMA_ACL_OR_COUNT'; END IF;
    DELETE FROM investment_os_internal.br_dol_history_silver_v1 WHERE capture_id=cid;
    DELETE FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=cid;
END;
$test$;
