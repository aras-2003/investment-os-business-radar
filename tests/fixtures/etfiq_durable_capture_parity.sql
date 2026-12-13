-- Synthetic event identities only; finalizer authority is NOT tested here.
DO $test$
DECLARE
    url text := 'https://etfiq.com/funds/spy/technical/';
    rows jsonb := '[{"code":"DR_EQ_SPY_MA200_DISTANCE","date":"2024-01-12",
        "value":2.5,"source_url":"https://etfiq.com/funds/spy/technical/",
        "release_reference":"ETFIQ 2024-01-12","price_basis":"DISTRIBUTION_ADJUSTED",
        "capture_method":"automated_etfiq_display_metric_v1"}]';
    first_time timestamptz := '2024-01-15 12:00:00+00';
    second_time timestamptz := '2024-01-15 13:00:00+00';
    first_env jsonb;
    second_env jsonb;
    first_result jsonb;
    second_result jsonb;
    replay jsonb;
    cid uuid;
    expected jsonb;
    prior_count bigint;
    rejected boolean;
    scenario record;
BEGIN
    SELECT count(*) INTO prior_count FROM investment_os_internal.br_bronze_capture_v1;
    first_env := investment_os_internal.br_bronze_etfiq_computed_capture_v1(url,repeat('a',64),rows);
    second_env := investment_os_internal.br_bronze_etfiq_computed_capture_v1(url,repeat('b',64),rows);
    first_result := investment_os_internal.br_bronze_etfiq_store_computed_v1(first_env,first_time);
    second_result := investment_os_internal.br_bronze_etfiq_store_computed_v1(second_env,second_time);
    replay := investment_os_internal.br_bronze_etfiq_store_computed_v1(first_env,first_time);
    cid := (first_result->>'capture_id')::uuid;
    IF first_result->>'inserted' IS DISTINCT FROM '1'
        OR second_result->>'inserted' IS DISTINCT FROM '0'
        OR replay->>'inserted' IS DISTINCT FROM '0'
        OR second_result->>'capture_id' IS DISTINCT FROM cid::text
        OR replay->>'capture_id' IS DISTINCT FROM cid::text
        OR first_result->>'body_sha256' IS DISTINCT FROM second_result->>'body_sha256'
        OR first_result->>'response_sha256' = second_result->>'response_sha256'
        OR first_result->>'retrieved_at_utc' = second_result->>'retrieved_at_utc'
        OR first_result->>'capture_retrieved_at_utc' IS DISTINCT FROM second_result->>'capture_retrieved_at_utc'
    THEN RAISE EXCEPTION 'ETFIQ_STORE_TEST_DEDUPE'; END IF;

    expected := investment_os_internal.br_bronze_etfiq_read_computed_v1(
        cid,repeat('b',64),second_time,clock_timestamp());
    IF expected IS DISTINCT FROM second_env
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1
            WHERE source_profile='ETFIQ_COMPUTED_PAGE_V1') <> 1
        OR EXISTS (
            SELECT 1 FROM investment_os_internal.br_bronze_capture_v1
            WHERE capture_id=cid AND (convert_from(body,'UTF8')::jsonb ? 'response_sha256'
                OR convert_from(body,'UTF8')::jsonb ? 'response_hash_basis')
        )
    THEN RAISE EXCEPTION 'ETFIQ_STORE_TEST_READ'; END IF;

    FOR scenario IN SELECT * FROM (VALUES
        (first_env,first_time-interval '1 second'),
        (first_env,'infinity'::timestamptz),
        (jsonb_set(first_env,'{rows,0,raw_price}','100'::jsonb),first_time),
        (jsonb_set(first_env,'{projection_sha256}',to_jsonb(repeat('c',64))),first_time)
    ) t(env,stamp)
    LOOP
        rejected := false;
        BEGIN
            PERFORM investment_os_internal.br_bronze_etfiq_store_computed_v1(scenario.env,scenario.stamp);
        EXCEPTION WHEN raise_exception THEN rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'ETFIQ_STORE_TEST_BAD_WRITE_ACCEPTED'; END IF;
    END LOOP;

    FOR scenario IN SELECT * FROM (VALUES
        (repeat('b',64),second_time,second_time-interval '1 second'),
        (repeat('b',64),first_time-interval '1 second',clock_timestamp()),
        (repeat('b',64),first_time,first_time),
        ('invalid',second_time,clock_timestamp())
    ) t(hash,event_at,cutoff)
    LOOP
        rejected := false;
        BEGIN
            PERFORM investment_os_internal.br_bronze_etfiq_read_computed_v1(
                cid,scenario.hash,scenario.event_at,scenario.cutoff);
        EXCEPTION WHEN raise_exception THEN rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'ETFIQ_STORE_TEST_BAD_READ_ACCEPTED'; END IF;
    END LOOP;
    BEGIN
        PERFORM investment_os_internal.br_bronze_etfiq_store_computed_v1(
            investment_os_internal.br_bronze_etfiq_computed_capture_v1(
                url,repeat('c',64),jsonb_set(rows,'{0,value}','2.6'::jsonb)),second_time);
        RAISE EXCEPTION 'ETFIQ_TEST_ROLLBACK';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM <> 'ETFIQ_TEST_ROLLBACK' THEN RAISE; END IF;
    END;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1
        WHERE source_profile='ETFIQ_COMPUTED_PAGE_V1') <> 1
    THEN RAISE EXCEPTION 'ETFIQ_STORE_TEST_ROLLBACK'; END IF;
    IF has_function_privilege('anon',
        'investment_os_internal.br_bronze_etfiq_store_computed_v1(jsonb,timestamptz)','EXECUTE')
        OR has_function_privilege('authenticated',
        'investment_os_internal.br_bronze_etfiq_store_computed_v1(jsonb,timestamptz)','EXECUTE')
        OR has_function_privilege('service_role',
        'investment_os_internal.br_bronze_etfiq_store_computed_v1(jsonb,timestamptz)','EXECUTE')
        OR has_function_privilege('anon',
        'investment_os_internal.br_bronze_etfiq_read_computed_v1(uuid,text,timestamptz,timestamptz)','EXECUTE')
        OR has_function_privilege('authenticated',
        'investment_os_internal.br_bronze_etfiq_read_computed_v1(uuid,text,timestamptz,timestamptz)','EXECUTE')
        OR has_function_privilege('service_role',
        'investment_os_internal.br_bronze_etfiq_read_computed_v1(uuid,text,timestamptz,timestamptz)','EXECUTE')
    THEN RAISE EXCEPTION 'ETFIQ_STORE_TEST_ACL'; END IF;
    DELETE FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=cid;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>prior_count
    THEN RAISE EXCEPTION 'ETFIQ_STORE_TEST_CLEANUP'; END IF;
    RAISE NOTICE 'PASS: computed-only capture, replay, PIT, rollback, ACL and cleanup';
END;
$test$;
