DO $test$
DECLARE
    cap uuid := '00000000-0000-0000-0000-000000000001';
    cutoff timestamptz := TIMESTAMPTZ '2026-01-01 09:00+00';
    first_bound timestamptz;
    n int;
    rejected boolean;
    rel text := 'investment_os_internal.br_eodhd_retained_lineage_v1';
    fun text := 'investment_os_internal.br_silver_eodhd_bind_retained_v1(bigint,uuid,timestamptz)';
BEGIN
    SELECT investment_os_internal.br_silver_eodhd_bind_retained_v1(1,cap,cutoff) INTO n;
    IF n<>2 THEN RAISE EXCEPTION 'first write'; END IF;
    SELECT min(bound_at) INTO first_bound FROM investment_os_internal.br_eodhd_retained_lineage_v1;
    SELECT investment_os_internal.br_silver_eodhd_bind_retained_v1(1,cap,cutoff) INTO n;
    IF n<>0 OR (SELECT count(*) FROM investment_os_internal.br_eodhd_retained_lineage_v1)<>2
        OR EXISTS (
            SELECT 1 FROM investment_os_internal.br_eodhd_retained_lineage_v1
            WHERE original_available_at<>cutoff OR bound_at<first_bound OR bound_at<=cutoff
        ) THEN RAISE EXCEPTION 'replay or PIT'; END IF;
    UPDATE investment_os_internal.eodhd_binding_test_switch SET allowed=false;
    rejected := false;
    BEGIN
        PERFORM investment_os_internal.br_silver_eodhd_bind_retained_v1(1,cap,cutoff);
    EXCEPTION WHEN no_data_found THEN rejected := true;
    END;
    IF NOT rejected THEN RAISE EXCEPTION 'revoked reader'; END IF;
    UPDATE investment_os_internal.eodhd_binding_test_switch SET allowed=true,count_sessions=199;
    rejected := false;
    BEGIN
        PERFORM investment_os_internal.br_silver_eodhd_bind_retained_v1(1,cap,cutoff);
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'EODHD_BIND_INCOMPLETE' THEN RAISE; END IF;
        rejected := true;
    END;
    IF NOT rejected THEN RAISE EXCEPTION 'incomplete reader'; END IF;
    UPDATE investment_os_internal.eodhd_binding_test_switch SET count_sessions=200;
    UPDATE investment_os_internal.br_bronze_capture_v1 SET body=body||decode('00','hex');
    rejected := false;
    BEGIN
        PERFORM investment_os_internal.br_silver_eodhd_bind_retained_v1(1,cap,cutoff);
    EXCEPTION WHEN no_data_found THEN rejected := true;
    END;
    IF NOT rejected THEN RAISE EXCEPTION 'tampered capture'; END IF;
    UPDATE investment_os_internal.br_bronze_capture_v1 SET body=convert_to('synthetic original','UTF8');
    INSERT INTO investment_os_internal.br_bronze_capture_v1
    SELECT '00000000-0000-0000-0000-000000000002',source_profile,source_url,retrieved_at,
        recorded_at,media_type,parser_version,body,body_sha256
    FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=cap;
    rejected := false;
    BEGIN
        PERFORM investment_os_internal.br_silver_eodhd_bind_retained_v1(
            1,'00000000-0000-0000-0000-000000000002',cutoff
        );
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'EODHD_BIND_CONFLICT' THEN RAISE; END IF;
        rejected := true;
    END;
    IF NOT rejected OR (SELECT count(*) FROM investment_os_internal.br_eodhd_retained_lineage_v1)<>2
        THEN RAISE EXCEPTION 'conflict or partial write'; END IF;
    IF EXISTS (
        SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
        WHERE has_table_privilege(r,rel,'SELECT,INSERT,UPDATE,DELETE')
            OR has_function_privilege(r,fun,'EXECUTE')
    ) OR NOT (SELECT relrowsecurity FROM pg_class WHERE oid=rel::regclass)
        THEN RAISE EXCEPTION 'ACL'; END IF;
END;
$test$;
